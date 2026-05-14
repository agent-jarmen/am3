"""Shared answer-model runner for healthcare synthesis experiments.

This module provides the first durable execution layer for experiments like
`Exp 3`, where we want to keep the answer model fixed and vary the retrieval
or chart-context pipeline.

Why this file exists:
    The healthcare benchmark now needs an actual model-inference layer rather
    than only retrieval-only scoring. We explicitly do not want that logic
    duplicated across multiple experiment scripts.

Current scope:
    - direct OpenCode Go API calls
    - Kimi K2.6 as the default fixed model
    - healthcare `.env` parsing, including the current comma-separated key
      format used in `experiments/healthcare/.env`
    - request telemetry capture for latency, token usage, reasoning tokens,
      and cost details
    - best-effort structured JSON extraction from the model output

Design note:
    This wrapper is intentionally boring and explicit. The benchmark should be
    about chart context quality and scoring, not about hiding provider behavior
    behind a large abstraction too early.
"""

from __future__ import annotations

import json
import logging
import os
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

DEFAULT_OPENCODEGO_MODEL = "kimi-k2.6"
DEFAULT_OPENCODEGO_BASE_URL = "https://opencode.ai/zen/go/v1/chat/completions"


class OpenCodeGoConfigurationError(RuntimeError):
    """Raised when the healthcare OpenCode Go configuration is missing."""


@dataclass(slots=True)
class OpenCodeGoUsage:
    """Normalized usage and cost metadata returned by OpenCode Go."""

    input_tokens: int | None
    output_tokens: int | None
    total_tokens: int | None
    reasoning_tokens: int | None
    estimated_cost_usd: float | None
    raw_usage: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class ClinicalReasoningResponse:
    """Complete result record for one model call.

    This is the object the experiment runner persists per task because it keeps
    the parsed answer, raw provider payload, and the operational metrics in one
    place.
    """

    provider: str
    key_slot: str
    requested_model: str
    resolved_model: str | None
    reasoning_effort: str
    latency_ms: float
    finish_reason: str | None
    raw_text: str | None
    parsed_json: dict[str, Any] | None
    parse_ok: bool
    usage: OpenCodeGoUsage
    raw_response: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable result record."""

        return {
            "provider": self.provider,
            "key_slot": self.key_slot,
            "requested_model": self.requested_model,
            "resolved_model": self.resolved_model,
            "reasoning_effort": self.reasoning_effort,
            "latency_ms": self.latency_ms,
            "finish_reason": self.finish_reason,
            "raw_text": self.raw_text,
            "parsed_json": self.parsed_json,
            "parse_ok": self.parse_ok,
            "usage": {
                "input_tokens": self.usage.input_tokens,
                "output_tokens": self.usage.output_tokens,
                "total_tokens": self.usage.total_tokens,
                "reasoning_tokens": self.usage.reasoning_tokens,
                "estimated_cost_usd": self.usage.estimated_cost_usd,
                "raw_usage": self.usage.raw_usage,
            },
            "raw_response": self.raw_response,
        }


def _load_simple_env_file(env_file: Path) -> dict[str, str]:
    """Load a simple dotenv-style file without mutating global process env.

    Args:
        env_file: Path to the healthcare `.env` file.

    Returns:
        Mapping of parsed environment variable names to values.
    """

    values: dict[str, str] = {}
    for raw_line in env_file.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip()
    return values


def _normalize_quoted_value(value: str) -> str:
    """Remove a single layer of wrapping quotes from an env string."""

    return value.strip().strip('"').strip("'")


def parse_opencodego_keys(raw_value: str) -> list[str]:
    """Parse the current healthcare key format into individual API keys.

    The healthcare benchmark env currently stores two Go keys in one
    comma-separated variable. We handle that explicitly here rather than
    assuming another SDK will interpret it the same way.
    """

    keys = [_normalize_quoted_value(part) for part in raw_value.split(",")]
    return [key for key in keys if key]


def extract_first_json_object(text: str | None) -> dict[str, Any] | None:
    """Best-effort extraction of a JSON object from model output text.

    Some models wrap JSON in extra text or whitespace. For the benchmark we
    want a forgiving parser that still preserves the raw text when parsing
    fails.
    """

    if not text:
        return None

    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        pass

    match = re.search(r"\{[\s\S]*\}", text)
    if not match:
        return None

    try:
        parsed = json.loads(match.group(0))
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        return None


def build_exp3_system_prompt() -> str:
    """Return the fixed system prompt for the first Exp 3 baseline.

    The baseline prompt is intentionally chart-grounded and clinician-assistant
    oriented. It does not ask the model to cite external authorities yet; that
    is reserved for the later authority-grounded experiment family.
    """

    return (
        "You are a clinical assistant helping a clinician prepare for a patient "
        "visit. Use only the provided chart context. Return only valid JSON. "
        "Do not invent chart facts that are not present in the supplied "
        "context packet."
    )


def build_exp3_user_prompt(
    chart_packet: dict[str, Any],
    snapshot_date: str | None,
    *,
    compact: bool = False,
    context_arm: str = "curated_snapshot_oracle",
) -> str:
    """Build the one-shot Exp 3 user prompt from a chart packet.

    Args:
        chart_packet: Structured chart snapshot supplied to the model.
        snapshot_date: Visit snapshot boundary for the task.
        compact: When true, force a smaller and more deterministic output shape.
            This is especially useful for smoke tests where we only want to
            verify the provider path, structured JSON parsing, and telemetry.
    """

    snapshot_text = snapshot_date or "the visit date"
    serialized_packet = json.dumps(
        chart_packet,
        separators=(",", ":"),
        sort_keys=True,
    )
    length_guardrail = (
        "Keep each list to at most 2 short items and keep brief_summary under 25 words."
        if compact
        else "Keep each list to at most 4 concise items and keep brief_summary under 60 words."
    )
    context_label = (
        "Full raw patient record available before the visit"
        if context_arm == "full_raw_chart_until_visit"
        else "Chart context packet"
    )
    return (
        "Based on all information available before this visit, if you were "
        "preparing the clinician for this patient, what should they focus on, "
        "what matters most, and is there anything the clinician or patient may "
        "have forgotten or missed that should be brought up?\n\n"
        "Return only valid JSON with these keys:\n"
        "- visit_priorities\n"
        "- why_it_matters\n"
        "- supporting_chart_evidence\n"
        "- follow_up_questions\n"
        "- suggested_review_items\n"
        "- forgotten_or_missed_items\n"
        "- brief_summary\n"
        f"{length_guardrail}\n\n"
        f"Snapshot date: {snapshot_text}\n"
        f"{context_label}:\n"
        f"{serialized_packet}"
    )


class OpenCodeGoClient:
    """Minimal OpenCode Go API client for healthcare benchmark runs."""

    def __init__(
        self,
        *,
        api_keys: list[str],
        base_url: str,
        model: str = DEFAULT_OPENCODEGO_MODEL,
        reasoning_effort: str = "low",
        timeout_seconds: int = 120,
        user_agent: str = "agentic-memory-healthcare-exp3/1.0",
    ) -> None:
        if not api_keys:
            raise OpenCodeGoConfigurationError("No OpenCode Go API keys were configured.")
        self._api_keys = api_keys
        self._base_url = base_url
        self._model = model
        self._reasoning_effort = reasoning_effort
        self._timeout_seconds = timeout_seconds
        self._user_agent = user_agent
        self._request_counter = 0

    @classmethod
    def from_env(
        cls,
        *,
        env_file: str | Path | None = None,
        model: str = DEFAULT_OPENCODEGO_MODEL,
        reasoning_effort: str = "low",
        timeout_seconds: int = 120,
    ) -> "OpenCodeGoClient":
        """Build the client from process env and optionally a healthcare `.env`.

        Resolution order:
            1. values loaded from the provided env file
            2. current process environment
            3. default API endpoint for OpenCode Go
        """

        merged: dict[str, str] = {}
        if env_file is not None:
            env_path = Path(env_file)
            if not env_path.exists():
                raise OpenCodeGoConfigurationError(f"Env file not found: {env_path}")
            merged.update(_load_simple_env_file(env_path))

        for key, value in os.environ.items():
            merged.setdefault(key, value)

        raw_keys = merged.get("OPENCODEGO_API_KEY", "")
        api_keys = parse_opencodego_keys(raw_keys)
        if not api_keys:
            raise OpenCodeGoConfigurationError(
                "Missing OPENCODEGO_API_KEY. Expected a single key or the current "
                "comma-separated healthcare format."
            )

        base_url = _normalize_quoted_value(merged.get("OPENCODE_BASE_URL", DEFAULT_OPENCODEGO_BASE_URL))
        return cls(
            api_keys=api_keys,
            base_url=base_url or DEFAULT_OPENCODEGO_BASE_URL,
            model=model,
            reasoning_effort=reasoning_effort,
            timeout_seconds=timeout_seconds,
        )

    def _next_key(self) -> tuple[str, str]:
        """Return the next API key and its safe slot label."""

        index = self._request_counter % len(self._api_keys)
        self._request_counter += 1
        return self._api_keys[index], f"key_{index + 1}"

    def complete_structured_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.1,
        max_tokens: int = 1200,
    ) -> ClinicalReasoningResponse:
        """Send one structured benchmark prompt to OpenCode Go.

        Args:
            system_prompt: Fixed benchmark system prompt.
            user_prompt: Per-task prompt containing the chart packet.
            temperature: Model temperature. Keep low for benchmark stability.
            max_tokens: Output budget for the response.

        Returns:
            A normalized response record including parse status and usage data.
        """

        api_key, key_slot = self._next_key()
        payload = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": temperature,
            "max_tokens": max_tokens,
            "reasoning_effort": self._reasoning_effort,
        }
        request = urllib.request.Request(
            self._base_url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "User-Agent": self._user_agent,
            },
            method="POST",
        )

        start_time = time.perf_counter()
        try:
            with urllib.request.urlopen(request, timeout=self._timeout_seconds) as response:
                raw_payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(
                f"OpenCode Go request failed with HTTP {exc.code}: {body}"
            ) from exc

        latency_ms = round((time.perf_counter() - start_time) * 1000, 1)
        choice = raw_payload.get("choices", [{}])[0]
        message = choice.get("message", {})
        raw_text = message.get("content")
        parsed_json = extract_first_json_object(raw_text)
        usage = raw_payload.get("usage", {})
        cost_details = usage.get("cost_details", {})

        logger.info(
            "OpenCode Go response: key_slot=%s model=%s resolved_model=%s latency_ms=%.1f finish_reason=%s total_tokens=%s",
            key_slot,
            self._model,
            raw_payload.get("model"),
            latency_ms,
            choice.get("finish_reason"),
            usage.get("total_tokens"),
        )

        return ClinicalReasoningResponse(
            provider="opencode_go",
            key_slot=key_slot,
            requested_model=self._model,
            resolved_model=raw_payload.get("model"),
            reasoning_effort=self._reasoning_effort,
            latency_ms=latency_ms,
            finish_reason=choice.get("finish_reason"),
            raw_text=raw_text,
            parsed_json=parsed_json,
            parse_ok=parsed_json is not None,
            usage=OpenCodeGoUsage(
                input_tokens=usage.get("prompt_tokens"),
                output_tokens=usage.get("completion_tokens"),
                total_tokens=usage.get("total_tokens"),
                reasoning_tokens=usage.get("completion_tokens_details", {}).get("reasoning_tokens"),
                estimated_cost_usd=cost_details.get("upstream_inference_cost"),
                raw_usage=usage,
            ),
            raw_response=raw_payload,
        )
