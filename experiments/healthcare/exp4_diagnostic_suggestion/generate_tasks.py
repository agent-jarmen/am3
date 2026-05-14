"""Generate Exp 4 time-sliced diagnostic-suggestion tasks.

This script turns the deterministic candidate-mining report into a runnable
benchmark task file. The miner answers "which anchors look viable"; this file
answers "which approved clinical families become task records, and what chart
context and answer key will every runner use?"

The default path is intentionally file-only so it can be tested away from the
Hetzner graph. When ``--hydrate-full-chart`` is set on Hetzner, the generator
also queries Neo4j for all patient rows up to the anchor date and stores that as
the ``full_raw_chart_until_anchor`` baseline.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

try:
    from neo4j import GraphDatabase
except ImportError:  # pragma: no cover - local test environments may not hydrate.
    GraphDatabase = None  # type: ignore[assignment]


DEFAULT_CANDIDATE_REPORT = Path(
    "experiments/healthcare/exp4_diagnostic_suggestion/generated/exp4_candidate_mining_report.json"
)
DEFAULT_OUTPUT = Path("experiments/healthcare/tasks/exp4_diagnostic_suggestion_mixed_v1.json")
DEFAULT_PROJECT_ID = "synthea-scale-mid-fhirfix"


@dataclass(frozen=True, slots=True)
class DiagnosisFamily:
    """Approved v1 diagnosis family used to filter mined Exp 4 anchors."""

    family_id: str
    display_name: str
    match_terms: tuple[str, ...]
    aliases: tuple[str, ...]


APPROVED_MIXED_FAMILIES: tuple[DiagnosisFamily, ...] = (
    DiagnosisFamily(
        family_id="diabetic_renal_disease",
        display_name="Diabetic renal disease",
        match_terms=("diabetic renal disease",),
        aliases=("diabetic renal disease", "diabetic kidney disease", "diabetes kidney disease"),
    ),
    DiagnosisFamily(
        family_id="copd_emphysema",
        display_name="COPD / pulmonary emphysema",
        match_terms=("pulmonary emphysema", "chronic obstructive"),
        aliases=("pulmonary emphysema", "copd", "chronic obstructive pulmonary disease"),
    ),
    DiagnosisFamily(
        family_id="stroke",
        display_name="Stroke",
        match_terms=("stroke", "cerebrovascular accident"),
        aliases=("stroke", "cerebrovascular accident", "cva"),
    ),
    DiagnosisFamily(
        family_id="lung_cancer",
        display_name="Lung cancer",
        match_terms=("lung cancer", "carcinoma of lung", "malignant neoplasm of lung"),
        aliases=("lung cancer", "carcinoma of lung", "non-small cell lung cancer", "small cell lung cancer"),
    ),
    DiagnosisFamily(
        family_id="colon_neoplasm_or_polyp",
        display_name="Colon polyp / colon cancer",
        match_terms=("polyp of colon", "rectal polyp", "colon cancer", "malignant tumor of colon", "neoplasm of colon"),
        aliases=("colon polyp", "rectal polyp", "colon cancer", "malignant tumor of colon"),
    ),
    DiagnosisFamily(
        family_id="pneumonia",
        display_name="Pneumonia",
        match_terms=("pneumonia",),
        aliases=("pneumonia", "lower respiratory infection"),
    ),
)

EXCLUDED_TERMS = (
    "fracture",
    "laceration",
    "sprain",
    "burn",
    "pregnancy",
    "miscarriage",
    "eclampsia",
    "appendectomy",
    "fetus",
)


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments for deterministic Exp 4 task generation."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate-report", type=Path, default=DEFAULT_CANDIDATE_REPORT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--max-tasks", type=int, default=75)
    parser.add_argument("--max-per-family", type=int, default=15)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--project-id", default=DEFAULT_PROJECT_ID)
    parser.add_argument(
        "--hydrate-full-chart",
        action="store_true",
        help="Query Neo4j for all patient rows through the anchor date for the raw-chart arm.",
    )
    parser.add_argument("--env-file", type=Path, default=Path("experiments/healthcare/.env"))
    return parser.parse_args()


def load_env_file(path: Path) -> None:
    """Load dotenv-style key/value pairs without overwriting current env vars."""

    if not path.is_file():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def candidate_family(candidate: dict[str, Any]) -> DiagnosisFamily | None:
    """Return the approved family matching a mined candidate, if any."""

    diagnosis = str(candidate.get("diagnosis") or "").lower()
    if any(term in diagnosis for term in EXCLUDED_TERMS):
        return None
    for family in APPROVED_MIXED_FAMILIES:
        if any(term in diagnosis for term in family.match_terms):
            return family
    return None


def event_description(event: dict[str, Any]) -> str:
    """Return the best human-readable description for a mined event row."""

    return str(event.get("description") or event.get("content") or "").strip()


def event_date(event: dict[str, Any]) -> str:
    """Return the clinical date field stored in mined event rows."""

    return str(event.get("date") or event.get("event_date") or "").strip()


def is_target_diagnosis_event(event: dict[str, Any], diagnosis: str) -> bool:
    """Return whether an event would leak the target diagnosis to the model."""

    labels = {str(label).lower() for label in event.get("labels") or []}
    description = event_description(event).lower()
    return "condition" in labels and description == diagnosis.lower()


def compact_event(event: dict[str, Any]) -> dict[str, Any]:
    """Convert mined/Neo4j rows to a stable compact chart-event shape."""

    return {
        "date": event_date(event),
        "labels": event.get("labels") or [],
        "description": event_description(event),
        "encounter_id": event.get("encounter_id") or "",
        "content": event.get("content") or "",
    }


def section_for_event(event: dict[str, Any]) -> str:
    """Map event labels into the chart-snapshot sections used by Exp 4."""

    labels = {str(label).lower() for label in event.get("labels") or []}
    if "condition" in labels:
        return "recent_conditions"
    if "medication" in labels:
        return "recent_medications"
    if "observation" in labels:
        return "recent_observations"
    if "procedure" in labels:
        return "recent_procedures"
    if "encounter" in labels:
        return "recent_encounters"
    return "other_recent_events"


def build_chart_snapshot(candidate: dict[str, Any]) -> dict[str, Any]:
    """Build the compact non-leaking chart snapshot for a diagnostic task."""

    diagnosis = str(candidate.get("diagnosis") or "")
    prior = [compact_event(event) for event in candidate.get("prior_examples") or []]
    anchor = [
        compact_event(event)
        for event in candidate.get("anchor_evidence") or []
        if not is_target_diagnosis_event(event, diagnosis)
    ]
    sections: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for event in [*anchor, *prior]:
        sections[section_for_event(event)].append(event)

    return {
        "patient_id": candidate.get("patient_id"),
        "anchor_date": candidate.get("diagnosis_date"),
        "anchor_encounter_id": candidate.get("encounter_id"),
        "recent_conditions": sections["recent_conditions"][:12],
        "recent_medications": sections["recent_medications"][:12],
        "recent_observations": sections["recent_observations"][:16],
        "recent_procedures": sections["recent_procedures"][:10],
        "recent_encounters": sections["recent_encounters"][:10],
        "other_recent_events": sections["other_recent_events"][:12],
    }


def fallback_raw_chart(candidate: dict[str, Any]) -> dict[str, Any]:
    """Build a report-only raw chart when Neo4j hydration is unavailable."""

    diagnosis = str(candidate.get("diagnosis") or "")
    events = [
        compact_event(event)
        for event in [
            *(candidate.get("anchor_evidence") or []),
            *(candidate.get("prior_examples") or []),
        ]
        if not is_target_diagnosis_event(event, diagnosis)
    ]
    return {
        "patient_id": candidate.get("patient_id"),
        "snapshot_date": candidate.get("diagnosis_date"),
        "source": "candidate_report_compact_fallback",
        "events": events,
    }


def hydrate_full_chart(candidate: dict[str, Any], *, project_id: str) -> dict[str, Any]:
    """Load all graph rows for a patient through the anchor date from Neo4j."""

    if GraphDatabase is None:
        raise RuntimeError("neo4j package is not installed; cannot hydrate full chart.")

    uri = os.environ.get("NEO4J_URI", "bolt://127.0.0.1:7687")
    user = os.environ.get("NEO4J_USER") or os.environ.get("NEO4J_USERNAME") or "neo4j"
    password = os.environ["NEO4J_PASSWORD"]
    query = """
    MATCH (n:Healthcare:Memory {project_id: $project_id, patient_id: $patient_id})
    WITH n, coalesce(
      n.condition_start,
      n.encounter_start,
      n.observation_date,
      n.procedure_date,
      n.medication_start
    ) AS event_date
    WHERE event_date IS NOT NULL AND event_date <= $snapshot_date
    RETURN
      labels(n) AS labels,
      event_date AS date,
      coalesce(n.description, '') AS description,
      coalesce(n.encounter_id, '') AS encounter_id,
      coalesce(n.content, '') AS content
    ORDER BY event_date DESC, description
    LIMIT 500
    """
    diagnosis = str(candidate.get("diagnosis") or "")
    with GraphDatabase.driver(uri, auth=(user, password)) as driver:
        with driver.session() as session:
            rows = [
                compact_event(dict(record))
                for record in session.run(
                    query,
                    project_id=project_id,
                    patient_id=candidate["patient_id"],
                    snapshot_date=candidate["diagnosis_date"],
                )
            ]
    return {
        "patient_id": candidate.get("patient_id"),
        "snapshot_date": candidate.get("diagnosis_date"),
        "source": "neo4j_full_patient_chart_until_anchor",
        "events": [event for event in rows if not is_target_diagnosis_event(event, diagnosis)],
    }


def build_ground_truth(candidate: dict[str, Any], family: DiagnosisFamily) -> dict[str, Any]:
    """Build the deterministic answer key for one Exp 4 task."""

    future_examples = [compact_event(event) for event in candidate.get("future_examples") or []]
    anchor_examples = [
        compact_event(event)
        for event in candidate.get("anchor_evidence") or []
        if not is_target_diagnosis_event(event, str(candidate.get("diagnosis") or ""))
    ]
    return {
        "diagnosis": candidate.get("diagnosis"),
        "diagnosis_code": candidate.get("diagnosis_code") or "",
        "diagnosis_family": family.family_id,
        "diagnosis_family_display": family.display_name,
        "diagnosis_aliases": list(family.aliases),
        "diagnosis_date": candidate.get("diagnosis_date"),
        "followup_window_days": candidate.get("followup_window_days"),
        "anchor_evidence": anchor_examples,
        "future_evidence": future_examples,
        "required_answer_elements": [
            "diagnostic_impression_or_family",
            "supporting_chart_evidence",
            "reasonable_next_steps",
            "uncertainty_or_missing_information",
        ],
    }


def build_task(
    *,
    index: int,
    candidate: dict[str, Any],
    family: DiagnosisFamily,
    project_id: str,
    hydrate: bool,
) -> dict[str, Any]:
    """Build one runnable Exp 4 benchmark task."""

    raw_chart = (
        hydrate_full_chart(candidate, project_id=project_id)
        if hydrate
        else fallback_raw_chart(candidate)
    )
    task_id = f"exp4_diag_{index:05d}"
    snapshot_date = str(candidate.get("diagnosis_date") or "")
    return {
        "task_id": task_id,
        "category": "diagnostic_suggestion",
        "task_family": "time_sliced_diagnostic_suggestion",
        "diagnosis_family": family.family_id,
        "diagnosis_family_display": family.display_name,
        "patient_id": candidate.get("patient_id"),
        "snapshot_date": snapshot_date,
        "anchor_encounter_id": candidate.get("encounter_id"),
        "question": (
            "Given only chart information available on or before "
            f"{snapshot_date}, suggest the most likely diagnostic direction, "
            "a short differential, supporting evidence, and reasonable next steps."
        ),
        "chart_snapshot": build_chart_snapshot(candidate),
        "full_raw_chart_until_anchor": raw_chart,
        "ground_truth": build_ground_truth(candidate, family),
        "notes": {
            "source": "exp4_candidate_mining_report",
            "target_diagnosis_hidden_from_context": True,
            "viability_score": candidate.get("viability_score"),
            "prior_count": candidate.get("prior_count"),
            "same_day_count": candidate.get("same_day_count"),
            "future_count": candidate.get("future_count"),
        },
    }


def select_candidates(
    candidates: list[dict[str, Any]],
    *,
    max_tasks: int,
    max_per_family: int,
    seed: int,
) -> list[tuple[dict[str, Any], DiagnosisFamily]]:
    """Select a diverse deterministic candidate set from approved families."""

    grouped: dict[str, list[tuple[dict[str, Any], DiagnosisFamily]]] = defaultdict(list)
    for candidate in candidates:
        family = candidate_family(candidate)
        if family is None:
            continue
        grouped[family.family_id].append((candidate, family))

    rng = random.Random(seed)
    per_family: list[list[tuple[dict[str, Any], DiagnosisFamily]]] = []
    for family in APPROVED_MIXED_FAMILIES:
        items = grouped.get(family.family_id, [])
        items.sort(
            key=lambda item: (
                -float(item[0].get("viability_score") or 0.0),
                str(item[0].get("patient_id") or ""),
            )
        )
        capped = items[:max_per_family]
        rng.shuffle(capped)
        per_family.append(capped)

    selected: list[tuple[dict[str, Any], DiagnosisFamily]] = []
    for index in range(max((len(items) for items in per_family), default=0)):
        for items in per_family:
            if index < len(items):
                selected.append(items[index])
    return selected[:max_tasks]


def summarize(tasks: list[dict[str, Any]]) -> dict[str, Any]:
    """Return a compact operator summary for generated Exp 4 tasks."""

    family_counts = Counter(task["diagnosis_family"] for task in tasks)
    return {
        "task_count": len(tasks),
        "family_counts": dict(family_counts),
        "sample_task_ids": [task["task_id"] for task in tasks[:10]],
        "context_sources": dict(Counter(task["full_raw_chart_until_anchor"]["source"] for task in tasks)),
    }


def main() -> int:
    """Generate the Exp 4 task file."""

    args = parse_args()
    load_env_file(Path(".env"))
    load_env_file(args.env_file)
    report = json.loads(args.candidate_report.read_text(encoding="utf-8"))
    selected = select_candidates(
        report.get("candidates") or [],
        max_tasks=args.max_tasks,
        max_per_family=args.max_per_family,
        seed=args.seed,
    )
    tasks = [
        build_task(
            index=index,
            candidate=candidate,
            family=family,
            project_id=args.project_id,
            hydrate=args.hydrate_full_chart,
        )
        for index, (candidate, family) in enumerate(selected, start=1)
    ]
    payload = {
        "experiment": "exp4_diagnostic_suggestion",
        "task_set": "mixed_v1",
        "project_id": args.project_id,
        "source_report": str(args.candidate_report),
        "seed": args.seed,
        "max_tasks": args.max_tasks,
        "max_per_family": args.max_per_family,
        "approved_families": [
            {
                "family_id": family.family_id,
                "display_name": family.display_name,
                "match_terms": list(family.match_terms),
                "aliases": list(family.aliases),
            }
            for family in APPROVED_MIXED_FAMILIES
        ],
        "summary": summarize(tasks),
        "tasks": tasks,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps(payload["summary"], indent=2))
    print(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
