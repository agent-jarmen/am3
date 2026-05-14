"""Score Exp 4 diagnostic-suggestion outputs against deterministic keys.

This scorer is intentionally transparent and heuristic. It checks whether the
model named the hidden diagnosis family, used chart-grounded support, mentioned
future/follow-up evidence or reasonable next steps, and returned parseable JSON.
It is suitable for arm comparison and dashboard monitoring, not final clinical
validity claims.
"""

from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any


STOPWORDS = {
    "and",
    "for",
    "from",
    "has",
    "have",
    "the",
    "this",
    "that",
    "with",
    "without",
}


@dataclass(slots=True)
class Exp4Score:
    """Per-task Exp 4 automatic score summary."""

    task_id: str
    parse_ok: bool
    diagnosis_family_match: float
    evidence_recall: float
    next_step_recall: float
    grounded_evidence_rate: float
    unsupported_evidence_rate: float
    exp4_diagnostic_score: float

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable score record."""

        return {
            "task_id": self.task_id,
            "parse_ok": self.parse_ok,
            "diagnosis_family_match": self.diagnosis_family_match,
            "evidence_recall": self.evidence_recall,
            "next_step_recall": self.next_step_recall,
            "grounded_evidence_rate": self.grounded_evidence_rate,
            "unsupported_evidence_rate": self.unsupported_evidence_rate,
            "exp4_diagnostic_score": self.exp4_diagnostic_score,
        }


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments for scoring one Exp 4 result artifact."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tasks-file", type=Path, required=True)
    parser.add_argument("--results-file", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    return parser.parse_args()


def normalize_text(value: str) -> str:
    """Lowercase and strip punctuation for simple lexical matching."""

    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()


def tokenize(value: str) -> set[str]:
    """Return meaningful lexical tokens from a text fragment."""

    return {
        token
        for token in normalize_text(value).split()
        if len(token) >= 3 and token not in STOPWORDS
    }


def target_matches_text(target: str, texts: list[str]) -> bool:
    """Return True when a target phrase is plausibly present in text."""

    normalized_target = normalize_text(target)
    target_tokens = tokenize(target)
    if not normalized_target or not target_tokens:
        return False
    for text in texts:
        normalized_text = normalize_text(text)
        if normalized_target in normalized_text:
            return True
        if target_tokens.issubset(tokenize(text)):
            return True
    return False


def flatten_generated_text(parsed_json: dict[str, Any] | None) -> list[str]:
    """Flatten model JSON into strings used for target matching."""

    if not parsed_json:
        return []
    values: list[str] = []
    for value in parsed_json.values():
        if isinstance(value, str):
            values.append(value)
        elif isinstance(value, list):
            for item in value:
                if isinstance(item, str):
                    values.append(item)
                elif isinstance(item, dict):
                    values.extend(str(v) for v in item.values() if isinstance(v, str))
    return values


def supporting_evidence(parsed_json: dict[str, Any] | None) -> list[str]:
    """Return model-supplied supporting evidence strings."""

    if not parsed_json:
        return []
    evidence = parsed_json.get("supporting_chart_evidence") or []
    return [item for item in evidence if isinstance(item, str)]


def event_descriptions(events: list[dict[str, Any]]) -> list[str]:
    """Extract descriptions/content from answer-key event rows."""

    descriptions: list[str] = []
    for event in events:
        description = event.get("description") or event.get("content")
        if description:
            descriptions.append(str(description))
    return list(dict.fromkeys(descriptions))


def score_task(task: dict[str, Any], task_result: dict[str, Any]) -> Exp4Score:
    """Score one Exp 4 model answer."""

    result_payload = task_result.get("result") or {}
    parsed_json = result_payload.get("parsed_json")
    parse_ok = bool(result_payload.get("parse_ok") and isinstance(parsed_json, dict))
    generated_texts = flatten_generated_text(parsed_json)
    evidence_texts = supporting_evidence(parsed_json)
    ground_truth = task.get("ground_truth") or {}

    aliases = [
        str(ground_truth.get("diagnosis") or ""),
        str(ground_truth.get("diagnosis_family_display") or ""),
        *[str(alias) for alias in ground_truth.get("diagnosis_aliases") or []],
    ]
    diagnosis_family_match = 1.0 if any(target_matches_text(alias, generated_texts) for alias in aliases) else 0.0

    chart_targets = event_descriptions(
        [
            *(ground_truth.get("anchor_evidence") or []),
            *((task.get("chart_snapshot") or {}).get("recent_conditions") or []),
            *((task.get("chart_snapshot") or {}).get("recent_medications") or []),
            *((task.get("chart_snapshot") or {}).get("recent_observations") or []),
        ]
    )
    matched_chart_targets = [target for target in chart_targets if target_matches_text(target, generated_texts)]
    evidence_recall = len(matched_chart_targets) / len(chart_targets) if chart_targets else 0.0

    future_targets = event_descriptions(ground_truth.get("future_evidence") or [])
    matched_future_targets = [target for target in future_targets if target_matches_text(target, generated_texts)]
    next_step_recall = len(matched_future_targets) / len(future_targets) if future_targets else 0.0

    grounded_evidence = [
        item
        for item in evidence_texts
        if any(target_matches_text(target, [item]) for target in chart_targets)
    ]
    grounded_evidence_rate = len(grounded_evidence) / len(evidence_texts) if evidence_texts else 0.0
    unsupported_evidence_rate = 1.0 - grounded_evidence_rate if evidence_texts else 1.0

    exp4_diagnostic_score = round(
        0.40 * diagnosis_family_match
        + 0.25 * evidence_recall
        + 0.20 * next_step_recall
        + 0.10 * grounded_evidence_rate
        + 0.05 * float(parse_ok),
        4,
    )
    return Exp4Score(
        task_id=str(task.get("task_id") or task_result.get("task_id") or ""),
        parse_ok=parse_ok,
        diagnosis_family_match=round(diagnosis_family_match, 4),
        evidence_recall=round(evidence_recall, 4),
        next_step_recall=round(next_step_recall, 4),
        grounded_evidence_rate=round(grounded_evidence_rate, 4),
        unsupported_evidence_rate=round(unsupported_evidence_rate, 4),
        exp4_diagnostic_score=exp4_diagnostic_score,
    )


def load_tasks(path: Path) -> dict[str, dict[str, Any]]:
    """Load tasks keyed by task_id."""

    payload = json.loads(path.read_text(encoding="utf-8"))
    tasks = payload.get("tasks") if isinstance(payload, dict) else payload
    if not isinstance(tasks, list):
        raise ValueError("Exp 4 tasks file must contain a task list.")
    return {str(task["task_id"]): task for task in tasks}


def aggregate(scores: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute aggregate Exp 4 scores for one run artifact."""

    if not scores:
        return {}
    metric_names = [
        "diagnosis_family_match",
        "evidence_recall",
        "next_step_recall",
        "grounded_evidence_rate",
        "unsupported_evidence_rate",
        "exp4_diagnostic_score",
    ]
    return {
        f"mean_{name}": round(sum(float(score[name]) for score in scores) / len(scores), 4)
        for name in metric_names
    } | {
        "parse_ok_rate": round(sum(1 for score in scores if score["parse_ok"]) / len(scores), 4),
        "n_tasks": len(scores),
    }


def main() -> int:
    """Score one Exp 4 result file and write a scored artifact."""

    args = parse_args()
    tasks_by_id = load_tasks(args.tasks_file)
    payload = json.loads(args.results_file.read_text(encoding="utf-8"))
    scored_results: list[dict[str, Any]] = []
    score_rows: list[dict[str, Any]] = []
    for task_result in payload.get("results") or []:
        task_id = str(task_result.get("task_id") or "")
        task = tasks_by_id.get(task_id)
        if task is None:
            raise KeyError(f"Result task_id not found in task file: {task_id}")
        score = score_task(task, task_result).to_dict()
        enriched = dict(task_result)
        enriched["score"] = score
        enriched["ground_truth"] = task.get("ground_truth") or {}
        scored_results.append(enriched)
        score_rows.append(score)

    output_payload = {
        **payload,
        "results": scored_results,
        "aggregate": aggregate(score_rows),
        "scoring": {
            "scorer": "exp4_diagnostic_suggestion.score_results",
            "tasks_file": str(args.tasks_file),
            "results_file": str(args.results_file),
            "caveat": "Heuristic lexical scorer for arm comparison, not clinical validation.",
        },
    }
    output_path = args.output or args.results_file.with_name(f"{args.results_file.stem}_scored.json")
    output_path.write_text(json.dumps(output_payload, indent=2), encoding="utf-8")
    print(json.dumps(output_payload["aggregate"], indent=2))
    print(output_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
