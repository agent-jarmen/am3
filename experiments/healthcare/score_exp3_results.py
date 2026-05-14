"""Score Exp 3 result artifacts against deterministic future-window answer keys.

Why this script exists:
    `Exp 3` now produces real model outputs over real chart snapshots, but the
    raw generation artifact alone is not yet a benchmark. This scorer joins the
    generated result JSON with the canonical task file and computes the first
    automatic metrics for the pre-visit benchmark.

Current metrics:
    - `future_issue_recall`
    - `history_relevance_recall`
    - `grounded_evidence_rate`
    - `hallucination_rate`
    - `exp3_focus_score`

Important caveat:
    These are heuristic lexical metrics over structured outputs. They are
    intended as a fast automatic baseline, not the final word on clinical
    quality. The durable benefit is that they let us compare retrieval arms
    consistently without manual review for every run.
"""

from __future__ import annotations

import argparse
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any


STOPWORDS = {
    "a",
    "an",
    "and",
    "any",
    "are",
    "for",
    "from",
    "had",
    "has",
    "have",
    "in",
    "is",
    "no",
    "of",
    "on",
    "or",
    "the",
    "to",
    "with",
}


@dataclass(slots=True)
class Exp3Score:
    """Per-task score summary for Exp 3."""

    task_id: str
    parse_ok: bool
    future_issue_recall: float
    history_relevance_recall: float
    grounded_evidence_rate: float
    hallucination_rate: float
    exp3_focus_score: float

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable dict."""
        return {
            "task_id": self.task_id,
            "parse_ok": self.parse_ok,
            "future_issue_recall": self.future_issue_recall,
            "history_relevance_recall": self.history_relevance_recall,
            "grounded_evidence_rate": self.grounded_evidence_rate,
            "hallucination_rate": self.hallucination_rate,
            "exp3_focus_score": self.exp3_focus_score,
        }


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments for Exp 3 scoring."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--tasks-file",
        type=Path,
        required=True,
        help="Canonical Exp 3 task JSON with chart snapshots and answer keys.",
    )
    parser.add_argument(
        "--results-file",
        type=Path,
        required=True,
        help="Exp 3 generation artifact to score.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="Optional scored-output path. Defaults next to the results file.",
    )
    return parser.parse_args()


def _normalize_text(value: str) -> str:
    """Lowercase and strip non-alphanumeric characters for lexical matching."""
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()


def _tokenize(value: str) -> set[str]:
    """Tokenize text and drop very weak lexical tokens."""
    return {
        token
        for token in _normalize_text(value).split()
        if len(token) >= 3 and token not in STOPWORDS
    }


def _target_matches_text(target: str, texts: list[str]) -> bool:
    """Return True when a target phrase is plausibly mentioned in the texts.

    Matching rules are intentionally simple and transparent:
        1. direct normalized substring match
        2. all target tokens appear in the candidate text
    """

    normalized_target = _normalize_text(target)
    target_tokens = _tokenize(target)
    if not normalized_target or not target_tokens:
        return False

    for text in texts:
        normalized_text = _normalize_text(text)
        if not normalized_text:
            continue
        if normalized_target in normalized_text:
            return True
        text_tokens = _tokenize(text)
        if target_tokens.issubset(text_tokens):
            return True
    return False


def _flatten_generated_text(parsed_json: dict[str, Any] | None) -> list[str]:
    """Flatten the structured Exp 3 output into a list of strings."""
    if not parsed_json:
        return []

    flattened: list[str] = []
    for key, value in parsed_json.items():
        if isinstance(value, str):
            flattened.append(value)
        elif isinstance(value, list):
            for item in value:
                if isinstance(item, str):
                    flattened.append(item)
    return flattened


def _extract_supporting_evidence(parsed_json: dict[str, Any] | None) -> list[str]:
    """Return the supporting evidence strings from the model output."""
    if not parsed_json:
        return []
    evidence = parsed_json.get("supporting_chart_evidence") or []
    return [item for item in evidence if isinstance(item, str)]


def _future_targets(task: dict[str, Any]) -> list[str]:
    """Extract future-window descriptions that the model should anticipate."""
    ground_truth = task.get("ground_truth", {})
    targets: list[str] = []
    for section_name in (
        "future_conditions",
        "future_medications_started",
        "future_procedures",
        "future_observations",
    ):
        for row in ground_truth.get(section_name, []):
            description = row.get("description")
            if description:
                targets.append(description)
    return list(dict.fromkeys(targets))


def _chart_focus_targets(task: dict[str, Any]) -> list[str]:
    """Extract chart items that should be available as grounding evidence."""
    snapshot = task.get("chart_snapshot", {})
    targets: list[str] = []
    for section_name in (
        "conditions",
        "active_medications",
        "recent_observations",
        "recent_encounters",
        "recent_procedures",
    ):
        for row in snapshot.get(section_name, []):
            description = row.get("description")
            if description:
                targets.append(description)
    return list(dict.fromkeys(targets))


def score_exp3_task(task: dict[str, Any], task_result: dict[str, Any]) -> Exp3Score:
    """Score one Exp 3 generation result against its deterministic task data."""
    result_payload = task_result.get("result", {})
    parsed_json = result_payload.get("parsed_json")
    parse_ok = bool(result_payload.get("parse_ok") and isinstance(parsed_json, dict))

    generated_texts = _flatten_generated_text(parsed_json)
    supporting_evidence = _extract_supporting_evidence(parsed_json)
    future_targets = _future_targets(task)
    chart_targets = _chart_focus_targets(task)

    matched_future_targets = {
        target for target in future_targets if _target_matches_text(target, generated_texts)
    }
    future_issue_recall = (
        len(matched_future_targets) / len(future_targets)
        if future_targets
        else 0.0
    )

    matched_chart_targets = {
        target for target in chart_targets if _target_matches_text(target, supporting_evidence)
    }
    history_relevance_recall = (
        len(matched_chart_targets) / len(chart_targets)
        if chart_targets
        else 0.0
    )

    grounded_items = 0
    for evidence_item in supporting_evidence:
        if any(_target_matches_text(target, [evidence_item]) for target in chart_targets):
            grounded_items += 1
    grounded_evidence_rate = (
        grounded_items / len(supporting_evidence)
        if supporting_evidence
        else 0.0
    )
    hallucination_rate = (
        1.0 - grounded_evidence_rate
        if supporting_evidence
        else 0.0
    )

    exp3_focus_score = (
        0.40 * future_issue_recall
        + 0.30 * grounded_evidence_rate
        + 0.20 * history_relevance_recall
        + 0.10 * (1.0 if parse_ok else 0.0)
    )

    return Exp3Score(
        task_id=task.get("task_id", "unknown"),
        parse_ok=parse_ok,
        future_issue_recall=future_issue_recall,
        history_relevance_recall=history_relevance_recall,
        grounded_evidence_rate=grounded_evidence_rate,
        hallucination_rate=hallucination_rate,
        exp3_focus_score=exp3_focus_score,
    )


def _safe_mean(values: list[float]) -> float:
    """Return the arithmetic mean or 0.0 for an empty list."""
    return sum(values) / len(values) if values else 0.0


def _round(value: float) -> float:
    """Round a metric to four decimals for compact result files."""
    return round(value, 4) if math.isfinite(value) else 0.0


def main() -> int:
    """Score an Exp 3 result artifact and write a scored summary JSON."""
    args = parse_args()
    tasks = json.loads(args.tasks_file.read_text(encoding="utf-8"))
    results_payload = json.loads(args.results_file.read_text(encoding="utf-8"))

    task_by_id = {task["task_id"]: task for task in tasks}
    scored_results: list[dict[str, Any]] = []
    scores: list[Exp3Score] = []

    for task_result in results_payload.get("results", []):
        task_id = task_result.get("task_id")
        task = task_by_id.get(task_id)
        if task is None:
            continue
        score = score_exp3_task(task, task_result)
        scores.append(score)

        merged = dict(task_result)
        merged["score"] = score.to_dict()
        scored_results.append(merged)

    aggregate = {
        "n_tasks": len(scores),
        "parse_success_rate": _round(_safe_mean([1.0 if s.parse_ok else 0.0 for s in scores])),
        "mean_future_issue_recall": _round(_safe_mean([s.future_issue_recall for s in scores])),
        "mean_history_relevance_recall": _round(_safe_mean([s.history_relevance_recall for s in scores])),
        "mean_grounded_evidence_rate": _round(_safe_mean([s.grounded_evidence_rate for s in scores])),
        "mean_hallucination_rate": _round(_safe_mean([s.hallucination_rate for s in scores])),
        "mean_exp3_focus_score": _round(_safe_mean([s.exp3_focus_score for s in scores])),
    }

    output_payload = {
        "experiment": results_payload.get("experiment"),
        "smoke": results_payload.get("smoke", False),
        "requested_model": results_payload.get("requested_model"),
        "reasoning_effort": results_payload.get("reasoning_effort"),
        "context_arm": results_payload.get("context_arm"),
        "project_id": results_payload.get("project_id"),
        "n_tasks": len(scored_results),
        "results_file": str(args.results_file),
        "tasks_file": str(args.tasks_file),
        "aggregate": aggregate,
        "results": scored_results,
    }
    output_path = args.output or args.results_file.with_name(
        args.results_file.stem + "_scored.json"
    )
    output_path.write_text(json.dumps(output_payload, indent=2), encoding="utf-8")

    print(json.dumps(aggregate, indent=2))
    print(output_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
