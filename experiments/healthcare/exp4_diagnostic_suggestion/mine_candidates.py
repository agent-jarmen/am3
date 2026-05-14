"""Mine candidate tasks for Exp 4 time-sliced diagnostic suggestion.

This script is intentionally read-mostly and deterministic. It does not call an
LLM and does not create benchmark tasks yet. Its job is to inspect the current
Synthea healthcare graph on the Hetzner experiment host and answer a narrower
question:

    Which first-onset diagnosis events have enough prior chart context and
    enough follow-up evidence to support an Exp 4 diagnostic-suggestion task?

The output is a viability report plus example candidate records. A future task
generator can use these records to create the actual Exp 4 task JSON once the
clinician-facing prompt and scoring rubric are finalized.
"""

from __future__ import annotations

import argparse
import json
import os
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from neo4j import GraphDatabase


PROJECT_ID = "synthea-scale-mid-fhirfix"

VAGUE_OR_ADMIN_CONDITION_TERMS = (
    "normal pregnancy",
    "body mass index",
    "full-time employment",
    "part-time employment",
    "social isolation",
    "stress",
    "housing",
    "education",
)


@dataclass(slots=True)
class CandidateEvent:
    """One potential Exp 4 diagnostic-suggestion task anchor.

    Attributes:
        patient_id: Synthea patient UUID.
        diagnosis: Target condition description that appears after the snapshot.
        diagnosis_code: Source condition code when available.
        diagnosis_date: First onset date for this condition/code in the patient.
        encounter_id: Encounter linked to the target condition.
        prior_count: Number of patient chart rows before the diagnosis date.
        same_day_count: Number of patient chart rows on the diagnosis date.
        future_count: Number of follow-up rows inside the configured window.
        followup_window_days: Follow-up horizon used for future evidence.
        anchor_evidence: Same-day rows that could represent the complaint visit.
        prior_examples: Recent pre-diagnosis chart rows for context inspection.
        future_examples: Follow-up rows that could become answer-key evidence.
        viability_score: Simple deterministic score used only for ranking.
    """

    patient_id: str
    diagnosis: str
    diagnosis_code: str
    diagnosis_date: str
    encounter_id: str
    prior_count: int
    same_day_count: int
    future_count: int
    followup_window_days: int
    anchor_evidence: list[dict[str, Any]]
    prior_examples: list[dict[str, Any]]
    future_examples: list[dict[str, Any]]
    viability_score: float


def parse_args() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-id", default=PROJECT_ID)
    parser.add_argument("--limit", type=int, default=5000, help="Max condition rows to inspect.")
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument(
        "--offsets",
        help="Optional comma-separated offsets. When set, each offset scans --limit rows and results are merged.",
    )
    parser.add_argument("--followup-days", type=int, default=60)
    parser.add_argument("--min-prior", type=int, default=8)
    parser.add_argument("--min-same-day", type=int, default=2)
    parser.add_argument("--min-future", type=int, default=2)
    parser.add_argument("--max-examples-per-diagnosis", type=int, default=5)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("experiments/healthcare/exp4_diagnostic_suggestion/generated"),
    )
    parser.add_argument(
        "--ensure-indexes",
        action="store_true",
        help="Create non-unique helper indexes for patient/date mining queries.",
    )
    return parser.parse_args()


def load_env_file(path: Path) -> None:
    """Load key/value pairs from a dotenv file without overwriting env vars."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def parse_date(value: str | None) -> date | None:
    """Parse a YYYY-MM-DD string, returning None for missing/bad values."""
    if not value:
        return None
    try:
        return datetime.strptime(value[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def is_vague_condition(description: str) -> bool:
    """Return True for administrative or weakly diagnostic condition labels."""
    lowered = description.lower()
    return any(term in lowered for term in VAGUE_OR_ADMIN_CONDITION_TERMS)


def event_row(row: dict[str, Any]) -> dict[str, Any]:
    """Convert a Neo4j row to the compact event shape stored in reports."""
    labels = row.get("labels") or []
    return {
        "labels": labels,
        "date": row.get("event_date"),
        "description": row.get("description") or "",
        "encounter_id": row.get("encounter_id") or "",
        "content": row.get("content") or "",
    }


def ensure_indexes(driver: Any) -> None:
    """Create helper indexes used by the mining queries.

    These are ordinary non-unique indexes over the healthcare graph. They make
    patient-local window mining practical on the Hetzner benchmark database and
    are safe to leave in place for later experiment generators.
    """
    statements = [
        "CREATE INDEX healthcare_patient IF NOT EXISTS FOR (n:Healthcare) ON (n.patient_id)",
        "CREATE INDEX healthcare_project IF NOT EXISTS FOR (n:Healthcare) ON (n.project_id)",
        "CREATE INDEX healthcare_condition_patient IF NOT EXISTS FOR (n:Condition) ON (n.patient_id)",
        "CREATE INDEX healthcare_condition_start IF NOT EXISTS FOR (n:Condition) ON (n.condition_start)",
        "CREATE INDEX healthcare_encounter_id IF NOT EXISTS FOR (n:Healthcare) ON (n.encounter_id)",
    ]
    with driver.session() as session:
        for statement in statements:
            session.run(statement).consume()


def iter_condition_rows(driver: Any, project_id: str, limit: int, offset: int) -> list[dict[str, Any]]:
    """Load a deterministic slice of candidate condition events."""
    query = """
    MATCH (c:Healthcare:Memory:Condition {project_id: $project_id})
    WHERE c.condition_start IS NOT NULL
      AND c.patient_id IS NOT NULL
      AND c.description IS NOT NULL
      AND c.encounter_id IS NOT NULL
    RETURN
      c.patient_id AS patient_id,
      c.description AS diagnosis,
      coalesce(c.icd_code, '') AS diagnosis_code,
      c.condition_start AS diagnosis_date,
      c.encounter_id AS encounter_id,
      c.content AS content
    ORDER BY c.condition_start, c.patient_id, c.description
    SKIP $offset
    LIMIT $limit
    """
    with driver.session() as session:
        return [dict(row) for row in session.run(query, project_id=project_id, offset=offset, limit=limit)]


def has_prior_same_condition(driver: Any, row: dict[str, Any], project_id: str) -> bool:
    """Return whether this diagnosis/code already occurred earlier for patient."""
    query = """
    MATCH (c:Healthcare:Memory:Condition {project_id: $project_id, patient_id: $patient_id})
    WHERE c.condition_start IS NOT NULL
      AND c.condition_start < $diagnosis_date
      AND (
        ($diagnosis_code <> '' AND coalesce(c.icd_code, '') = $diagnosis_code)
        OR c.description = $diagnosis
      )
    RETURN count(c) AS prior_count
    """
    with driver.session() as session:
        result = session.run(
            query,
            project_id=project_id,
            patient_id=row["patient_id"],
            diagnosis=row["diagnosis"],
            diagnosis_code=row.get("diagnosis_code") or "",
            diagnosis_date=row["diagnosis_date"],
        ).single()
    return bool(result and result["prior_count"] > 0)


def patient_window(driver: Any, project_id: str, patient_id: str, start: date, end: date) -> list[dict[str, Any]]:
    """Return patient rows whose clinical date falls inside [start, end]."""
    query = """
    MATCH (n:Healthcare:Memory {project_id: $project_id, patient_id: $patient_id})
    WITH n, coalesce(
      n.condition_start,
      n.encounter_start,
      n.observation_date,
      n.procedure_date,
      n.medication_start
    ) AS event_date
    WHERE event_date IS NOT NULL
      AND event_date >= $start_date
      AND event_date <= $end_date
    RETURN
      labels(n) AS labels,
      event_date AS event_date,
      n.description AS description,
      n.encounter_id AS encounter_id,
      n.content AS content
    ORDER BY event_date DESC, description
    LIMIT 80
    """
    with driver.session() as session:
        return [
            event_row(dict(record))
            for record in session.run(
                query,
                project_id=project_id,
                patient_id=patient_id,
                start_date=start.isoformat(),
                end_date=end.isoformat(),
            )
        ]


def count_patient_before(driver: Any, project_id: str, patient_id: str, before_date: date) -> int:
    """Count rows before the snapshot date for minimum-context filtering."""
    query = """
    MATCH (n:Healthcare:Memory {project_id: $project_id, patient_id: $patient_id})
    WITH n, coalesce(
      n.condition_start,
      n.encounter_start,
      n.observation_date,
      n.procedure_date,
      n.medication_start
    ) AS event_date
    WHERE event_date IS NOT NULL AND event_date < $before_date
    RETURN count(n) AS count
    """
    with driver.session() as session:
        record = session.run(
            query,
            project_id=project_id,
            patient_id=patient_id,
            before_date=before_date.isoformat(),
        ).single()
    return int(record["count"]) if record else 0


def rank_candidate(prior_count: int, same_day_count: int, future_count: int) -> float:
    """Return a simple deterministic viability score for sorting candidates."""
    return round(
        min(prior_count, 40) * 0.35
        + min(same_day_count, 12) * 1.25
        + min(future_count, 20) * 1.75,
        3,
    )


def mine_candidates(args: argparse.Namespace) -> dict[str, Any]:
    """Mine and summarize Exp 4 candidate anchors."""
    load_env_file(Path(".env"))
    load_env_file(Path("experiments/healthcare/.env"))

    uri = os.environ.get("NEO4J_URI", "bolt://127.0.0.1:7687")
    user = os.environ.get("NEO4J_USERNAME") or os.environ.get("NEO4J_USER", "neo4j")
    password = os.environ["NEO4J_PASSWORD"]

    candidates: list[CandidateEvent] = []
    reject_reasons: Counter[str] = Counter()
    diagnosis_counts: Counter[str] = Counter()
    examples_by_diagnosis: dict[str, int] = defaultdict(int)

    with GraphDatabase.driver(uri, auth=(user, password)) as driver:
        if args.ensure_indexes:
            ensure_indexes(driver)

        offsets = (
            [int(value.strip()) for value in args.offsets.split(",") if value.strip()]
            if args.offsets
            else [args.offset]
        )
        total_inspected = 0
        for offset in offsets:
            rows = iter_condition_rows(driver, args.project_id, args.limit, offset)
            total_inspected += len(rows)
            print(f"offset={offset} loaded={len(rows)}", flush=True)
            for index, row in enumerate(rows, start=1):
                _inspect_row(
                    driver=driver,
                    row=row,
                    args=args,
                    candidates=candidates,
                    reject_reasons=reject_reasons,
                    diagnosis_counts=diagnosis_counts,
                    examples_by_diagnosis=examples_by_diagnosis,
                )

                if index % 250 == 0:
                    print(
                        f"offset={offset} inspected={index} accepted={len(candidates)} rejects={sum(reject_reasons.values())}",
                        flush=True,
                    )

    candidates.sort(key=lambda item: item.viability_score, reverse=True)
    return {
        "project_id": args.project_id,
        "inspected_limit": args.limit,
        "offset": args.offset,
        "offsets": (
            [int(value.strip()) for value in args.offsets.split(",") if value.strip()]
            if args.offsets
            else [args.offset]
        ),
        "total_inspected": total_inspected,
        "followup_window_days": args.followup_days,
        "thresholds": {
            "min_prior": args.min_prior,
            "min_same_day": args.min_same_day,
            "min_future": args.min_future,
            "max_examples_per_diagnosis": args.max_examples_per_diagnosis,
        },
        "accepted_count": len(candidates),
        "reject_reasons": dict(reject_reasons.most_common()),
        "diagnosis_counts": dict(diagnosis_counts.most_common(50)),
        "candidates": [asdict(candidate) for candidate in candidates],
        "top_candidates": [asdict(candidate) for candidate in candidates[:100]],
    }


def _inspect_row(
    driver: Any,
    row: dict[str, Any],
    args: argparse.Namespace,
    candidates: list[CandidateEvent],
    reject_reasons: Counter[str],
    diagnosis_counts: Counter[str],
    examples_by_diagnosis: dict[str, int],
) -> None:
    """Inspect one condition row and append a candidate when it passes filters."""
    diagnosis = row["diagnosis"]
    diagnosis_date = parse_date(row["diagnosis_date"])
    if not diagnosis_date:
        reject_reasons["bad_diagnosis_date"] += 1
        return
    if is_vague_condition(diagnosis):
        reject_reasons["vague_or_administrative_condition"] += 1
        return
    if has_prior_same_condition(driver, row, args.project_id):
        reject_reasons["not_first_occurrence"] += 1
        return

    patient_id = row["patient_id"]
    prior_count = count_patient_before(driver, args.project_id, patient_id, diagnosis_date)
    if prior_count < args.min_prior:
        reject_reasons["insufficient_prior_context"] += 1
        return

    same_day_rows = patient_window(driver, args.project_id, patient_id, diagnosis_date, diagnosis_date)
    if len(same_day_rows) < args.min_same_day:
        reject_reasons["insufficient_anchor_visit_context"] += 1
        return

    future_rows = patient_window(
        driver,
        args.project_id,
        patient_id,
        diagnosis_date + timedelta(days=1),
        diagnosis_date + timedelta(days=args.followup_days),
    )
    if len(future_rows) < args.min_future:
        reject_reasons["insufficient_followup_evidence"] += 1
        return

    if examples_by_diagnosis[diagnosis] >= args.max_examples_per_diagnosis:
        reject_reasons["diagnosis_example_cap"] += 1
        return

    prior_examples = patient_window(
        driver,
        args.project_id,
        patient_id,
        diagnosis_date - timedelta(days=365),
        diagnosis_date - timedelta(days=1),
    )[:12]
    candidate = CandidateEvent(
        patient_id=patient_id,
        diagnosis=diagnosis,
        diagnosis_code=row.get("diagnosis_code") or "",
        diagnosis_date=diagnosis_date.isoformat(),
        encounter_id=row["encounter_id"],
        prior_count=prior_count,
        same_day_count=len(same_day_rows),
        future_count=len(future_rows),
        followup_window_days=args.followup_days,
        anchor_evidence=same_day_rows[:12],
        prior_examples=prior_examples,
        future_examples=future_rows[:12],
        viability_score=rank_candidate(prior_count, len(same_day_rows), len(future_rows)),
    )
    candidates.append(candidate)
    diagnosis_counts[diagnosis] += 1
    examples_by_diagnosis[diagnosis] += 1


def render_markdown(report: dict[str, Any]) -> str:
    """Render a compact human-readable viability report."""
    lines = [
        "# Exp 4 Candidate Mining Report",
        "",
        f"- Project: `{report['project_id']}`",
        f"- Slice size per offset: `{report['inspected_limit']}` condition rows",
        f"- Offsets scanned: `{', '.join(str(offset) for offset in report['offsets'])}`",
        f"- Total condition rows inspected: `{report['total_inspected']}`",
        f"- Follow-up window: `{report['followup_window_days']}` days",
        f"- Accepted candidates: `{report['accepted_count']}`",
        "",
        "## Reject Reasons",
        "",
    ]
    for reason, count in report["reject_reasons"].items():
        lines.append(f"- `{reason}`: {count}")

    lines.extend(["", "## Top Diagnosis Families", ""])
    for diagnosis, count in report["diagnosis_counts"].items():
        lines.append(f"- {diagnosis}: {count}")

    lines.extend(["", "## Highest-Ranked Examples", ""])
    for candidate in report["top_candidates"][:15]:
        lines.append(
            "- "
            f"`{candidate['diagnosis_date']}` "
            f"{candidate['diagnosis']} "
            f"(patient `{candidate['patient_id'][:8]}`, "
            f"prior={candidate['prior_count']}, same_day={candidate['same_day_count']}, "
            f"future={candidate['future_count']}, score={candidate['viability_score']})"
        )
    lines.extend(
        [
            "",
            "## Interpretation",
            "",
            "This report identifies viable anchors only. It does not prove clinical realism,",
            "and it does not create final Exp 4 tasks. Before task generation, review the",
            "diagnosis families for whether the same-day Synthea rows look like a plausible",
            "complaint/diagnostic visit rather than only post-diagnosis administrative coding.",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> int:
    """CLI entry point."""
    args = parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    report = mine_candidates(args)
    json_path = args.output_dir / "exp4_candidate_mining_report.json"
    md_path = args.output_dir / "EXP4_CANDIDATE_MINING_REPORT.md"
    json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    md_path.write_text(render_markdown(report), encoding="utf-8")
    print(json.dumps({"json": str(json_path), "markdown": str(md_path), "accepted": report["accepted_count"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
