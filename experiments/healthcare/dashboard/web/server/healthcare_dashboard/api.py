"""Read-only HTTP API for healthcare experiment dashboard data.

SQL mirrors ``DASHBOARD_BUILD_AGENT_PROMPT.md``; user filters are always passed
as query parameters (parameterized) to avoid injection.
"""

from __future__ import annotations

from datetime import UTC, datetime
from enum import Enum
from functools import lru_cache
import json
import os
from pathlib import Path
import re
import subprocess
from typing import Annotated, Any, Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, Field
from psycopg import OperationalError, ProgrammingError

from healthcare_dashboard.db import cursor

router = APIRouter(prefix="/api")

ANSWER_SORT_COLUMNS = frozenset(
    {"exp3_focus_score", "exp4_diagnostic_score", "total_tokens", "latency_ms", "estimated_cost_usd"}
)

ACTIVE_PROCESS_PATTERN = r"run_exp3_remaining_arms|exp3_previsit_focus\.py|exp[0-9_].*\.py"
TASK_PROGRESS_PATTERN = re.compile(r"Running Exp 3 task (?P<current>\d+)/(?P<total>\d+)")
ARM_LOG_PATTERN = re.compile(r"^exp(?P<experiment>\d+)_(?P<arm>.+)_full_(?P<date>\d{8})\.log$")
DEFAULT_SYNTHEA_SOURCE_ROOT = Path(
    "/root/synthea-source/synthea_1m_fhir_3_0_May_24/output_1"
)


class SortOrder(str, Enum):
    asc = "asc"
    desc = "desc"


class InfoCommentCreate(BaseModel):
    """User-submitted note for the dashboard info page."""

    author: str = Field(default="Anonymous", max_length=80)
    comment: str = Field(min_length=1, max_length=2000)


def dashboard_info_path() -> Path:
    """Return the editable experiment-info markdown file for the dashboard.

    The dashboard API reads this file at request time instead of baking it into
    the frontend bundle. Operators can update ``INFO.md`` in the repo on the
    Hetzner experiment host and refresh the page to see the latest wording.
    """

    return Path(__file__).resolve().parents[3] / "INFO.md"


def healthcare_root_path() -> Path:
    """Return the healthcare experiment root directory.

    The dashboard server package lives under
    ``experiments/healthcare/dashboard/web/server``. Walking back to the
    healthcare root lets API endpoints read task fixtures and result artifacts
    without depending on the service's current working directory.
    """

    return Path(__file__).resolve().parents[4]


def dashboard_info_comments_path() -> Path:
    """Return the VM-local JSONL file that stores collaborator comments.

    Comments are intentionally separate from ``INFO.md``. The write-up remains
    a reviewed repo document, while the comment file acts as lightweight
    private dashboard state for ideas, edits, and follow-up notes.
    """

    configured = os.environ.get("DASHBOARD_INFO_COMMENTS_PATH")
    if configured:
        return Path(configured)
    return dashboard_generated_path() / "info_comments.jsonl"


def dashboard_generated_path() -> Path:
    """Return the directory containing normalized dashboard artifacts."""

    configured = os.environ.get("HEALTHCARE_DASHBOARD_GENERATED_DIR", "").strip()
    if configured:
        return Path(configured)
    return Path(__file__).resolve().parents[3] / "generated"


def synthea_source_root_path() -> Path:
    """Return the original Synthea source chart root used for dashboard audit.

    The Exp 3 model inputs and score fixtures are normalized experiment JSON.
    This path points back to the original Synthea export so reviewers can see a
    chart-like view of the same synthetic patient instead of only row dumps.
    Operators can override the default when running the dashboard somewhere
    other than the Hetzner experiment host.
    """

    configured = os.environ.get("SYNTHEA_SOURCE_ROOT", "").strip()
    return Path(configured) if configured else DEFAULT_SYNTHEA_SOURCE_ROOT


def source_chart_index_cache_path() -> Path:
    """Return the VM-local cache path for the source chart patient index."""

    configured = os.environ.get("SYNTHEA_SOURCE_INDEX_PATH", "").strip()
    if configured:
        return Path(configured)
    return dashboard_generated_path() / "source_chart_index.json"


def _resource_reference_id(reference: str | None) -> str | None:
    """Extract the resource id from a FHIR reference like ``Patient/<id>``."""

    if not reference:
        return None
    return reference.rsplit("/", 1)[-1] if "/" in reference else reference


def _coding_display(value: Any) -> str | None:
    """Return the most readable display string from FHIR CodeableConcept data."""

    if isinstance(value, str):
        return value
    if not isinstance(value, dict):
        return None
    text = value.get("text")
    if isinstance(text, str) and text.strip():
        return text
    coding = value.get("coding")
    if isinstance(coding, list):
        for item in coding:
            if not isinstance(item, dict):
                continue
            display = item.get("display") or item.get("code")
            if isinstance(display, str) and display.strip():
                return display
    return None


def _coding_list(value: Any) -> list[str]:
    """Return readable labels from a FHIR list of CodeableConcept values."""

    if isinstance(value, list):
        labels = [_coding_display(item) for item in value]
        return [label for label in labels if label]
    label = _coding_display(value)
    return [label] if label else []


def _fhir_period_date(value: Any) -> str | None:
    """Return a compact date/time from a FHIR date, dateTime, or Period."""

    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        start = value.get("start")
        end = value.get("end")
        if start and end and start != end:
            return f"{start} to {end}"
        if isinstance(start, str):
            return start
        if isinstance(end, str):
            return end
    return None


def _fhir_value(value: dict[str, Any]) -> str | None:
    """Format the common FHIR observation/procedure value shapes for display."""

    if "valueQuantity" in value and isinstance(value["valueQuantity"], dict):
        quantity = value["valueQuantity"]
        number = quantity.get("value")
        unit = quantity.get("unit") or quantity.get("code")
        if number is not None and unit:
            return f"{number} {unit}"
        if number is not None:
            return str(number)
    for key in ("valueString", "valueBoolean", "valueInteger", "valueDateTime"):
        if key in value:
            return str(value[key])
    if "valueCodeableConcept" in value:
        return _coding_display(value["valueCodeableConcept"])
    return None


@lru_cache(maxsize=1)
def _source_chart_patient_index() -> dict[str, str]:
    """Build a patient id -> FHIR bundle path index for the source chart root.

    The source folder has more than 100k patient bundles, so the dashboard
    builds this index lazily once per process. The API still returns a clean
    ``not_found`` payload when the source root is missing or a patient is not in
    the exported corpus.
    """

    cache_path = source_chart_index_cache_path()
    cached = _load_json_file(cache_path)
    if isinstance(cached, dict) and isinstance(cached.get("patients"), dict):
        return {
            str(patient_id): str(path)
            for patient_id, path in cached["patients"].items()
            if isinstance(patient_id, str) and isinstance(path, str)
        }

    root = synthea_source_root_path()
    fhir_dir = root / "fhir"
    if not fhir_dir.exists():
        return {}

    index: dict[str, str] = {}
    for path in sorted(fhir_dir.glob("*.json")):
        payload = _load_json_file(path)
        if not isinstance(payload, dict):
            continue
        for entry in payload.get("entry", []):
            resource = entry.get("resource", {}) if isinstance(entry, dict) else {}
            if resource.get("resourceType") == "Patient" and resource.get("id"):
                index[str(resource["id"])] = str(path)
                break
    try:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = cache_path.with_suffix(".tmp")
        temp_path.write_text(
            json.dumps(
                {
                    "source_root": str(root),
                    "created_at": datetime.now(UTC).isoformat(),
                    "patient_count": len(index),
                    "patients": index,
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        temp_path.replace(cache_path)
    except OSError:
        # The endpoint can still function without a persisted cache; it will
        # just rebuild the in-process index after service restarts.
        pass
    return index


def _load_json_file(path: Path) -> dict[str, Any] | list[Any] | None:
    """Load one JSON file, returning None when it is unavailable or malformed."""

    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _iter_task_files() -> list[Path]:
    """Return task fixture files likely to contain review charts."""

    tasks_dir = healthcare_root_path() / "tasks"
    configured = os.environ.get("HEALTHCARE_DASHBOARD_TASK_FILES", "").strip()
    if configured:
        return [Path(item.strip()) for item in configured.split(",") if item.strip()]
    patterns = ("exp3_tasks_*.json", "exp4_*.json")
    files: list[Path] = []
    for pattern in patterns:
        files.extend(tasks_dir.glob(pattern))
    return sorted(set(files))


def _extract_tasks(payload: dict[str, Any] | list[Any] | None) -> list[dict[str, Any]]:
    """Normalize supported task-file shapes into a list of task dictionaries."""

    if isinstance(payload, list):
        return [task for task in payload if isinstance(task, dict)]
    if isinstance(payload, dict) and isinstance(payload.get("tasks"), list):
        return [task for task in payload["tasks"] if isinstance(task, dict)]
    return []


def _find_task_fixture(task_id: str) -> dict[str, Any] | None:
    """Find the task fixture that contains the patient chart and gold key."""

    for path in _iter_task_files():
        payload = _load_json_file(path)
        for task in _extract_tasks(payload):
            if task.get("task_id") == task_id:
                enriched = dict(task)
                enriched["_task_file"] = str(path)
                return enriched
    return None


def _find_result_task(source_file: str, task_index: int) -> dict[str, Any] | None:
    """Load one task result from a scored/raw result artifact when available."""

    if not source_file:
        return None
    path = healthcare_root_path() / "results" / source_file
    payload = _load_json_file(path)
    if not isinstance(payload, dict):
        return None
    results = payload.get("results")
    if not isinstance(results, list):
        return None
    zero_index = task_index - 1
    if zero_index < 0 or zero_index >= len(results):
        return None
    task_result = results[zero_index]
    return task_result if isinstance(task_result, dict) else None


def _render_source_chart(bundle: dict[str, Any]) -> dict[str, Any]:
    """Render one Synthea FHIR Bundle into dashboard-friendly chart sections.

    This is a presentation transform, not a clinical inference layer. It
    preserves the original FHIR resources and only groups fields already
    present in the patient bundle so reviewers can audit model answers against
    the source chart without relying on the experiment fixture's row dump.
    """

    resources: list[dict[str, Any]] = []
    for entry in bundle.get("entry", []):
        if isinstance(entry, dict) and isinstance(entry.get("resource"), dict):
            resources.append(entry["resource"])

    patient = next((item for item in resources if item.get("resourceType") == "Patient"), None)
    demographics: dict[str, Any] = {}
    if isinstance(patient, dict):
        names = []
        for name in patient.get("name", []):
            if not isinstance(name, dict):
                continue
            given = " ".join(str(item) for item in name.get("given", []) if item)
            family = str(name.get("family") or "")
            full = " ".join(part for part in [given, family] if part).strip()
            if full:
                names.append(full)
        addresses = []
        for address in patient.get("address", []):
            if not isinstance(address, dict):
                continue
            parts = []
            line = address.get("line")
            if isinstance(line, list):
                parts.extend(str(item) for item in line if item)
            for key in ("city", "state", "postalCode", "country"):
                if address.get(key):
                    parts.append(str(address[key]))
            if parts:
                addresses.append(", ".join(parts))
        demographics = {
            "id": patient.get("id"),
            "name": names[0] if names else None,
            "gender": patient.get("gender"),
            "birthDate": patient.get("birthDate"),
            "maritalStatus": _coding_display(patient.get("maritalStatus")),
            "address": addresses[0] if addresses else None,
        }

    encounters = []
    conditions = []
    medications = []
    observations = []
    procedures = []
    for resource in resources:
        rtype = resource.get("resourceType")
        if rtype == "Encounter":
            encounters.append({
                "id": resource.get("id"),
                "date": _fhir_period_date(resource.get("period")),
                "status": resource.get("status"),
                "class": (
                    resource.get("class", {}).get("code")
                    if isinstance(resource.get("class"), dict)
                    else resource.get("class")
                ),
                "type": _coding_list(resource.get("type")),
                "reason": _coding_list(resource.get("reason")),
            })
        elif rtype == "Condition":
            context = resource.get("context") or resource.get("encounter")
            conditions.append({
                "id": resource.get("id"),
                "date": (
                    _fhir_period_date(resource.get("onsetPeriod"))
                    or _fhir_period_date(resource.get("onsetDateTime"))
                    or resource.get("assertedDate")
                ),
                "status": _coding_display(resource.get("clinicalStatus")) or resource.get("clinicalStatus"),
                "condition": _coding_display(resource.get("code")),
                "encounter": _resource_reference_id(
                    context.get("reference") if isinstance(context, dict) else None
                ),
            })
        elif rtype in {"MedicationRequest", "MedicationStatement"}:
            context = resource.get("context") or resource.get("encounter")
            medication_ref = resource.get("medicationReference")
            medications.append({
                "id": resource.get("id"),
                "date": (
                    resource.get("authoredOn")
                    or _fhir_period_date(resource.get("effectivePeriod"))
                    or _fhir_period_date(resource.get("dateAsserted"))
                ),
                "status": resource.get("status"),
                "medication": (
                    _coding_display(resource.get("medicationCodeableConcept"))
                    or _resource_reference_id(
                        medication_ref.get("reference") if isinstance(medication_ref, dict) else None
                    )
                ),
                "encounter": _resource_reference_id(
                    context.get("reference") if isinstance(context, dict) else None
                ),
            })
        elif rtype == "Observation":
            encounter = resource.get("encounter")
            observations.append({
                "id": resource.get("id"),
                "date": resource.get("effectiveDateTime") or _fhir_period_date(resource.get("effectivePeriod")),
                "status": resource.get("status"),
                "observation": _coding_display(resource.get("code")),
                "value": _fhir_value(resource),
                "encounter": _resource_reference_id(
                    encounter.get("reference") if isinstance(encounter, dict) else None
                ),
            })
        elif rtype == "Procedure":
            encounter = resource.get("encounter")
            procedures.append({
                "id": resource.get("id"),
                "date": (
                    resource.get("performedDateTime")
                    or _fhir_period_date(resource.get("performedPeriod"))
                ),
                "status": resource.get("status"),
                "procedure": _coding_display(resource.get("code")),
                "encounter": _resource_reference_id(
                    encounter.get("reference") if isinstance(encounter, dict) else None
                ),
            })

    def sort_key(item: dict[str, Any]) -> str:
        return str(item.get("date") or "")

    return {
        "demographics": demographics,
        "encounters": sorted(encounters, key=sort_key),
        "conditions": sorted(conditions, key=sort_key),
        "medications": sorted(medications, key=sort_key),
        "observations": sorted(observations, key=sort_key),
        "procedures": sorted(procedures, key=sort_key),
        "counts": {
            "resources": len(resources),
            "encounters": len(encounters),
            "conditions": len(conditions),
            "medications": len(medications),
            "observations": len(observations),
            "procedures": len(procedures),
        },
    }


def experiment_log_dir() -> Path:
    """Return the VM-local directory where experiment runners write logs.

    The dashboard is deployed on the Hetzner experiment host, so reading the
    local log directory is the lowest-friction way to show live run progress.
    Operators can override the default in tests or alternate deployments with
    ``HEALTHCARE_EXPERIMENT_LOG_DIR``.
    """

    return Path(os.environ.get("HEALTHCARE_EXPERIMENT_LOG_DIR", "/root/logs"))


def _tail_text(path: Path, *, max_lines: int = 80) -> list[str]:
    """Return the last ``max_lines`` from a text log without raising on races."""

    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    return lines[-max_lines:]


def _active_processes() -> list[dict[str, Any]]:
    """Return currently active healthcare experiment-like processes.

    This intentionally shells out to ``pgrep`` instead of trying to be a process
    supervisor. The endpoint is observational only: it helps users follow long
    Hetzner runs from the dashboard, but it cannot start or stop jobs.
    """

    try:
        result = subprocess.run(
            ["pgrep", "-af", ACTIVE_PROCESS_PATTERN],
            check=False,
            capture_output=True,
            text=True,
            timeout=2,
        )
    except (OSError, subprocess.TimeoutExpired):
        return []

    rows: list[dict[str, Any]] = []
    for line in result.stdout.splitlines():
        if not line.strip():
            continue
        parts = line.split(" ", 1)
        if len(parts) != 2:
            continue
        pid, command = parts
        if "pgrep -af" in command:
            continue
        rows.append(
            {
                "pid": int(pid) if pid.isdigit() else pid,
                "command": command,
                "experiment": _command_value(command, "experiment") or _infer_experiment(command),
                "context_arm": _command_value(command, "--context-arm"),
                "tasks_file": _command_value(command, "--tasks-file"),
                "log_path": _infer_log_path(command),
            }
        )
    return rows


def _command_value(command: str, flag: str) -> str | None:
    """Extract a simple ``--flag value`` token from a process command string."""

    tokens = command.split()
    try:
        index = tokens.index(flag)
    except ValueError:
        return None
    if index + 1 >= len(tokens):
        return None
    return tokens[index + 1]


def _infer_experiment(command: str) -> str:
    """Infer a dashboard experiment name from a known runner command."""

    if "exp3_previsit_focus.py" in command:
        return "exp3_previsit_focus"
    match = re.search(r"(exp\d+)[\w/_-]*\.py", command)
    return match.group(1) if match else "unknown"


def _infer_log_path(command: str) -> str | None:
    """Infer the active log path for known shell orchestrators and runners."""

    if "run_exp3_remaining_arms.sh" in command:
        return str(experiment_log_dir() / "exp3_remaining_arms_20260424.log")
    arm = _command_value(command, "--context-arm")
    if arm:
        return str(experiment_log_dir() / f"exp3_{arm}_full_20260424.log")
    return None


def _summarize_log(path: Path) -> dict[str, Any]:
    """Summarize one experiment log file for the active-runs dashboard tab."""

    lines = _tail_text(path, max_lines=120)
    progress_current: int | None = None
    progress_total: int | None = None
    for line in reversed(lines):
        match = TASK_PROGRESS_PATTERN.search(line)
        if match:
            progress_current = int(match.group("current"))
            progress_total = int(match.group("total"))
            break

    arm_match = ARM_LOG_PATTERN.match(path.name)
    arm = arm_match.group("arm") if arm_match else None
    experiment = f"exp{arm_match.group('experiment')}" if arm_match else None
    stat = path.stat()
    return {
        "name": path.name,
        "path": str(path),
        "experiment": experiment,
        "context_arm": arm,
        "size_bytes": stat.st_size,
        "modified_at": datetime.fromtimestamp(stat.st_mtime, tz=UTC).isoformat(),
        "progress_current": progress_current,
        "progress_total": progress_total,
        "tail": lines[-40:],
    }


@router.get("/health")
def health() -> dict[str, str]:
    """Liveness probe; does not require DB."""
    return {"status": "ok"}


@router.get("/health/db")
def health_db() -> dict[str, str]:
    """Verify Postgres connectivity."""
    try:
        with cursor() as cur:
            cur.execute("SELECT 1 AS ok")
            row = cur.fetchone()
        if not row or row.get("ok") != 1:
            raise HTTPException(status_code=503, detail="unexpected_db_response")
        return {"status": "ok", "database": "connected"}
    except OperationalError as exc:
        raise HTTPException(
            status_code=503,
            detail={"error": "database_unavailable", "message": str(exc)},
        ) from exc


@router.get("/active-runs")
def active_runs() -> dict[str, Any]:
    """Return active experiment processes plus recent log tails.

    This endpoint powers the dashboard's Active Experiment tab. It is designed
    for the current Hetzner deployment model where experiment runners, logs,
    Postgres loading, and the dashboard all live on the same machine.
    """

    log_dir = experiment_log_dir()
    logs: list[dict[str, Any]] = []
    if log_dir.is_dir():
        log_paths = sorted(
            [
                *log_dir.glob("exp*_full_*.log"),
                *log_dir.glob("exp*_remaining_arms_*.log"),
            ],
            key=lambda path: path.stat().st_mtime,
            reverse=True,
        )
        logs = [_summarize_log(path) for path in log_paths[:12]]

    return {
        "checked_at": datetime.now(UTC).isoformat(),
        "log_dir": str(log_dir),
        "active_processes": _active_processes(),
        "logs": logs,
    }


@router.get("/info")
def experiment_info() -> dict[str, Any]:
    """Return dashboard write-up plus generated refresh metadata."""

    info_path = dashboard_info_path()
    if not info_path.is_file():
        raise HTTPException(
            status_code=404,
            detail={
                "error": "info_not_found",
                "path": str(info_path),
            },
        )
    generated_dir = dashboard_generated_path()
    return {
        "path": str(info_path),
        "markdown": info_path.read_text(encoding="utf-8"),
        "manifest": _load_json_file(generated_dir / "manifest.json"),
        "refresh_summary": _load_json_file(generated_dir / "refresh_summary.json"),
    }


@router.get("/info/comments")
def list_info_comments() -> list[dict[str, str]]:
    """Return collaborator comments for the dashboard info page."""

    comments_path = dashboard_info_comments_path()
    if not comments_path.is_file():
        return []

    comments: list[dict[str, str]] = []
    for line in comments_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            comments.append(
                {
                    "id": str(value.get("id", "")),
                    "author": str(value.get("author", "Anonymous")),
                    "comment": str(value.get("comment", "")),
                    "created_at": str(value.get("created_at", "")),
                }
            )
    return list(reversed(comments))


@router.post("/info/comments", status_code=201)
def create_info_comment(payload: InfoCommentCreate) -> dict[str, str]:
    """Append one collaborator comment without modifying ``INFO.md``."""

    comments_path = dashboard_info_comments_path()
    comments_path.parent.mkdir(parents=True, exist_ok=True)
    row = {
        "id": uuid4().hex,
        "author": payload.author.strip() or "Anonymous",
        "comment": payload.comment.strip(),
        "created_at": datetime.now(UTC).isoformat(),
    }
    if not row["comment"]:
        raise HTTPException(status_code=422, detail="comment is required")
    with comments_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, ensure_ascii=True) + "\n")
    return row


@router.get("/runs")
def list_runs(
    experiment: Annotated[str | None, Query(description="Filter by experiment name")] = None,
    context_arm: Annotated[str | None, Query(description="Filter by context arm")] = None,
) -> list[dict[str, Any]]:
    conditions: list[str] = ["TRUE"]
    params: list[Any] = []
    if experiment is not None:
        conditions.append("experiment = %s")
        params.append(experiment)
    if context_arm is not None:
        conditions.append("context_arm = %s")
        params.append(context_arm)
    where_clause = " AND ".join(conditions)
    sql = """
        SELECT
            run_id,
            experiment,
            variant,
            context_arm,
            n_tasks,
            requested_model,
            reasoning_effort,
            imported_at
        FROM experiment_runs
        WHERE {where_clause}
        ORDER BY imported_at DESC
    """.format(where_clause=where_clause)
    try:
        with cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()
        return jsonable_encoder(rows)
    except OperationalError as exc:
        raise HTTPException(
            status_code=503,
            detail={"error": "database_unavailable", "message": str(exc)},
        ) from exc


@router.get("/experiments")
def list_experiments() -> list[dict[str, Any]]:
    """Return one dashboard summary row per experiment.

    This endpoint is the dashboard's top-level navigation source. It keeps the
    UI organized by experiment first, then lets detail pages drill into arms
    and runs without guessing from raw row tables.
    """
    sql = """
        WITH run_summary AS (
            SELECT
                experiment,
                count(*)::bigint AS runs,
                count(DISTINCT NULLIF(context_arm, ''))::bigint AS arms,
                COALESCE(sum(n_tasks), 0)::bigint AS tasks,
                max(imported_at) AS latest_imported_at
            FROM experiment_runs
            GROUP BY experiment
        ),
        answer_summary AS (
            SELECT
                experiment,
                count(*)::bigint AS answers,
                round(avg(exp3_focus_score)::numeric, 4) AS avg_focus,
                round(avg(exp4_diagnostic_score)::numeric, 4) AS avg_diagnostic,
                round(avg(future_issue_recall)::numeric, 4) AS avg_future_recall,
                round(avg(history_relevance_recall)::numeric, 4) AS avg_history_recall,
                round(avg(grounded_evidence_rate)::numeric, 4) AS avg_grounded_rate,
                round(avg(hallucination_rate)::numeric, 4) AS avg_unsupported_rate,
                round(avg(total_tokens)::numeric, 1) AS avg_tokens,
                round(avg(latency_ms)::numeric, 1) AS avg_latency_ms
            FROM experiment_model_answers
            GROUP BY experiment
        ),
        task_summary AS (
            SELECT
                experiment,
                count(*)::bigint AS retrieval_rows,
                round(avg(precision)::numeric, 4) AS avg_precision,
                round(avg(recall)::numeric, 4) AS avg_recall,
                round(avg(f1)::numeric, 4) AS avg_f1,
                round(avg(reciprocal_rank)::numeric, 4) AS avg_mrr,
                round(avg(latency_ms)::numeric, 1) AS avg_retrieval_latency_ms
            FROM experiment_task_results
            GROUP BY experiment
        )
        SELECT
            r.experiment,
            r.runs,
            r.arms,
            r.tasks,
            COALESCE(a.answers, 0)::bigint AS answers,
            a.avg_focus,
            a.avg_diagnostic,
            a.avg_future_recall,
            a.avg_history_recall,
            a.avg_grounded_rate,
            a.avg_unsupported_rate,
            a.avg_tokens,
            a.avg_latency_ms,
            COALESCE(t.retrieval_rows, 0)::bigint AS retrieval_rows,
            t.avg_precision,
            t.avg_recall,
            t.avg_f1,
            t.avg_mrr,
            t.avg_retrieval_latency_ms,
            r.latest_imported_at
        FROM run_summary r
        LEFT JOIN answer_summary a ON a.experiment = r.experiment
        LEFT JOIN task_summary t ON t.experiment = r.experiment
        ORDER BY r.latest_imported_at DESC, r.experiment
    """
    try:
        with cursor() as cur:
            cur.execute(sql)
            rows = cur.fetchall()
        return jsonable_encoder(rows)
    except OperationalError as exc:
        raise HTTPException(
            status_code=503,
            detail={"error": "database_unavailable", "message": str(exc)},
        ) from exc


@router.get("/experiments/{experiment}/arms")
def experiment_arms(experiment: str) -> list[dict[str, Any]]:
    """Return arm summaries for one experiment.

    The grouping uses ``experiment_runs`` as the authoritative arm/run source
    so retrieval-only experiments still appear even when they have no model
    answer rows.
    """
    sql = """
        WITH run_summary AS (
            SELECT
                context_arm,
                count(*)::bigint AS runs,
                COALESCE(sum(n_tasks), 0)::bigint AS tasks,
                max(imported_at) AS latest_imported_at
            FROM experiment_runs
            WHERE experiment = %s
            GROUP BY context_arm
        ),
        answer_summary AS (
            SELECT
                context_arm,
                count(*)::bigint AS answers,
                round(avg(exp3_focus_score)::numeric, 4) AS avg_focus,
                round(avg(exp4_diagnostic_score)::numeric, 4) AS avg_diagnostic,
                round(avg(future_issue_recall)::numeric, 4) AS avg_future_recall,
                round(avg(history_relevance_recall)::numeric, 4) AS avg_history_recall,
                round(avg(grounded_evidence_rate)::numeric, 4) AS avg_grounded_rate,
                round(avg(hallucination_rate)::numeric, 4) AS avg_unsupported_rate,
                round(avg(total_tokens)::numeric, 1) AS avg_tokens,
                round(avg(latency_ms)::numeric, 1) AS avg_latency_ms,
                round(avg(estimated_cost_usd)::numeric, 6) AS avg_cost
            FROM experiment_model_answers
            WHERE experiment = %s
            GROUP BY context_arm
        ),
        task_summary AS (
            SELECT
                r.context_arm,
                count(t.task_id)::bigint AS retrieval_rows,
                round(avg(t.precision)::numeric, 4) AS avg_precision,
                round(avg(t.recall)::numeric, 4) AS avg_recall,
                round(avg(t.f1)::numeric, 4) AS avg_f1,
                round(avg(t.reciprocal_rank)::numeric, 4) AS avg_mrr,
                round(avg(t.latency_ms)::numeric, 1) AS avg_retrieval_latency_ms
            FROM experiment_runs r
            LEFT JOIN experiment_task_results t ON t.run_id = r.run_id
            WHERE r.experiment = %s
            GROUP BY r.context_arm
        )
        SELECT
            r.context_arm,
            r.runs,
            r.tasks,
            COALESCE(a.answers, 0)::bigint AS answers,
            a.avg_focus,
            a.avg_diagnostic,
            a.avg_future_recall,
            a.avg_history_recall,
            a.avg_grounded_rate,
            a.avg_unsupported_rate,
            a.avg_tokens,
            a.avg_latency_ms,
            a.avg_cost,
            COALESCE(t.retrieval_rows, 0)::bigint AS retrieval_rows,
            t.avg_precision,
            t.avg_recall,
            t.avg_f1,
            t.avg_mrr,
            t.avg_retrieval_latency_ms,
            r.latest_imported_at
        FROM run_summary r
        LEFT JOIN answer_summary a ON a.context_arm IS NOT DISTINCT FROM r.context_arm
        LEFT JOIN task_summary t ON t.context_arm IS NOT DISTINCT FROM r.context_arm
        ORDER BY r.context_arm NULLS LAST
    """
    try:
        with cursor() as cur:
            cur.execute(sql, (experiment, experiment, experiment))
            rows = cur.fetchall()
        return jsonable_encoder(rows)
    except OperationalError as exc:
        raise HTTPException(
            status_code=503,
            detail={"error": "database_unavailable", "message": str(exc)},
        ) from exc


@router.get("/experiments/{experiment}/arms/{context_arm}/runs")
def experiment_arm_runs(experiment: str, context_arm: str) -> list[dict[str, Any]]:
    """Return run-level metrics for one experiment arm.

    The experiment drill-down UI uses this endpoint after the user chooses:
    experiment -> arm. It joins answer rows only after the run grain has been
    selected, so each returned row remains one run with answer-derived summary
    metrics attached.
    """
    if context_arm == "__no_arm__":
        arm_filter = "(r.context_arm IS NULL OR r.context_arm = '')"
        params: tuple[Any, ...] = (experiment,)
    else:
        arm_filter = "r.context_arm = %s"
        params = (experiment, context_arm)

    sql = f"""
        WITH task_summary AS (
            SELECT
                run_id,
                count(task_id)::bigint AS retrieval_rows,
                round(avg(precision)::numeric, 4) AS avg_precision,
                round(avg(recall)::numeric, 4) AS avg_recall,
                round(avg(f1)::numeric, 4) AS avg_f1,
                round(avg(reciprocal_rank)::numeric, 4) AS avg_mrr,
                round(avg(latency_ms)::numeric, 1) AS avg_retrieval_latency_ms
            FROM experiment_task_results
            GROUP BY run_id
        )
        SELECT
            r.run_id,
            r.experiment,
            r.variant,
            r.context_arm,
            r.n_tasks,
            r.requested_model,
            r.reasoning_effort,
            r.imported_at,
            count(a.task_id)::bigint AS answers,
            round(avg(a.exp3_focus_score)::numeric, 4) AS avg_focus,
            round(avg(a.exp4_diagnostic_score)::numeric, 4) AS avg_diagnostic,
            round(avg(a.future_issue_recall)::numeric, 4) AS avg_future_recall,
            round(avg(a.history_relevance_recall)::numeric, 4) AS avg_history_recall,
            round(avg(a.grounded_evidence_rate)::numeric, 4) AS avg_grounded_rate,
            round(avg(a.hallucination_rate)::numeric, 4) AS avg_unsupported_rate,
            round(avg(a.total_tokens)::numeric, 1) AS avg_tokens,
            round(avg(a.latency_ms)::numeric, 1) AS avg_latency_ms,
            round(avg(a.estimated_cost_usd)::numeric, 6) AS avg_cost,
            count(*) FILTER (WHERE a.parse_ok IS TRUE)::bigint AS parse_ok_answers,
            COALESCE(t.retrieval_rows, 0)::bigint AS retrieval_rows,
            t.avg_precision,
            t.avg_recall,
            t.avg_f1,
            t.avg_mrr,
            t.avg_retrieval_latency_ms
        FROM experiment_runs r
        LEFT JOIN experiment_model_answers a ON a.run_id = r.run_id
        LEFT JOIN task_summary t ON t.run_id = r.run_id
        WHERE r.experiment = %s AND {arm_filter}
        GROUP BY
            r.run_id,
            r.experiment,
            r.variant,
            r.context_arm,
            r.n_tasks,
            r.requested_model,
            r.reasoning_effort,
            r.imported_at,
            t.retrieval_rows,
            t.avg_precision,
            t.avg_recall,
            t.avg_f1,
            t.avg_mrr,
            t.avg_retrieval_latency_ms
        ORDER BY r.imported_at DESC, r.run_id
    """
    try:
        with cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()
        return jsonable_encoder(rows)
    except OperationalError as exc:
        raise HTTPException(
            status_code=503,
            detail={"error": "database_unavailable", "message": str(exc)},
        ) from exc


@router.get("/arms/summary")
def arms_summary(
    include_smoke: Annotated[
        bool,
        Query(
            description="If false, exclude NULL/empty context_arm (smoke/dev rows).",
        ),
    ] = False,
    experiment: Annotated[str | None, Query(description="Optional experiment filter")] = None,
) -> list[dict[str, Any]]:
    conditions: list[str] = []
    params: list[Any] = []
    if not include_smoke:
        conditions.append("r.context_arm IS NOT NULL AND r.context_arm <> ''")
    if experiment is not None:
        conditions.append("r.experiment = %s")
        params.append(experiment)
    where = " AND ".join(conditions) if conditions else "TRUE"
    sql = f"""
        WITH run_summary AS (
            SELECT
                r.context_arm,
                count(*)::bigint AS runs,
                COALESCE(sum(r.n_tasks), 0)::bigint AS tasks
            FROM experiment_runs r
            WHERE {where}
            GROUP BY r.context_arm
        ),
        answer_summary AS (
            SELECT
                r.context_arm,
                count(a.task_id)::bigint AS answers,
                round(avg(a.exp3_focus_score)::numeric, 4) AS avg_focus,
                round(avg(a.exp4_diagnostic_score)::numeric, 4) AS avg_diagnostic,
                round(avg(a.future_issue_recall)::numeric, 4) AS avg_future_recall,
                round(avg(a.history_relevance_recall)::numeric, 4) AS avg_history_recall,
                round(avg(a.grounded_evidence_rate)::numeric, 4) AS avg_grounded_rate,
                round(avg(a.hallucination_rate)::numeric, 4) AS avg_unsupported_rate,
                round(avg(a.total_tokens)::numeric, 1) AS avg_tokens,
                round(avg(a.latency_ms)::numeric, 1) AS avg_latency_ms,
                round(avg(a.estimated_cost_usd)::numeric, 6) AS avg_cost
            FROM experiment_runs r
            LEFT JOIN experiment_model_answers a ON a.run_id = r.run_id
            WHERE {where}
            GROUP BY r.context_arm
        ),
        task_summary AS (
            SELECT
                r.context_arm,
                count(t.task_id)::bigint AS retrieval_rows,
                round(avg(t.precision)::numeric, 4) AS avg_precision,
                round(avg(t.recall)::numeric, 4) AS avg_recall,
                round(avg(t.f1)::numeric, 4) AS avg_f1,
                round(avg(t.reciprocal_rank)::numeric, 4) AS avg_mrr,
                round(avg(t.latency_ms)::numeric, 1) AS avg_retrieval_latency_ms
            FROM experiment_runs r
            LEFT JOIN experiment_task_results t ON t.run_id = r.run_id
            WHERE {where}
            GROUP BY r.context_arm
        )
        SELECT
            r.context_arm,
            COALESCE(a.answers, 0)::bigint AS answers,
            a.avg_focus,
            a.avg_diagnostic,
            a.avg_future_recall,
            a.avg_history_recall,
            a.avg_grounded_rate,
            a.avg_unsupported_rate,
            a.avg_tokens,
            a.avg_latency_ms,
            a.avg_cost,
            COALESCE(t.retrieval_rows, 0)::bigint AS retrieval_rows,
            t.avg_precision,
            t.avg_recall,
            t.avg_f1,
            t.avg_mrr,
            t.avg_retrieval_latency_ms
        FROM run_summary r
        LEFT JOIN answer_summary a ON a.context_arm IS NOT DISTINCT FROM r.context_arm
        LEFT JOIN task_summary t ON t.context_arm IS NOT DISTINCT FROM r.context_arm
        ORDER BY r.context_arm
    """
    try:
        with cursor() as cur:
            cur.execute(sql, [*params, *params, *params])
            rows = cur.fetchall()
        return jsonable_encoder(rows)
    except OperationalError as exc:
        raise HTTPException(
            status_code=503,
            detail={"error": "database_unavailable", "message": str(exc)},
        ) from exc


@router.get("/answers")
def list_answers(
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=500)] = 50,
    sort: Annotated[
        Literal["exp3_focus_score", "exp4_diagnostic_score", "total_tokens", "latency_ms", "estimated_cost_usd"],
        Query(description="Whitelist sort column"),
    ] = "exp3_focus_score",
    order: SortOrder = SortOrder.desc,
    run_id: Annotated[str | None, Query(description="Filter by run_id")] = None,
    experiment: Annotated[str | None, Query(description="Filter by experiment")] = None,
    context_arm: Annotated[str | None, Query()] = None,
    parse_ok: Annotated[bool | None, Query()] = None,
    patient_id: Annotated[str | None, Query()] = None,
    include_smoke: Annotated[bool, Query()] = False,
) -> dict[str, Any]:
    if sort not in ANSWER_SORT_COLUMNS:
        raise HTTPException(status_code=400, detail="invalid_sort_column")
    order_sql = "ASC" if order == SortOrder.asc else "DESC"
    # NULLS LAST for score sorts feels natural for "worst first" in desc
    nulls = "NULLS LAST" if order == SortOrder.desc else "NULLS FIRST"

    conditions: list[str] = ["TRUE"]
    params: list[Any] = []

    if not include_smoke:
        conditions.append("(context_arm IS NOT NULL AND context_arm <> '')")

    if run_id is not None:
        conditions.append("run_id = %s")
        params.append(run_id)

    if experiment is not None:
        conditions.append("experiment = %s")
        params.append(experiment)

    if context_arm is not None:
        conditions.append("context_arm = %s")
        params.append(context_arm)

    if parse_ok is not None:
        conditions.append("parse_ok = %s")
        params.append(parse_ok)

    if patient_id is not None:
        conditions.append("patient_id = %s")
        params.append(patient_id)

    where_clause = " AND ".join(conditions)
    offset = (page - 1) * page_size

    count_sql = f"""
        SELECT count(*)::bigint AS total
        FROM experiment_model_answers
        WHERE {where_clause}
    """
    # sort / order_sql / nulls are whitelisted; offset/limit are bound as parameters.
    data_sql = f"""
        SELECT
            run_id,
            task_index,
            task_id,
            patient_id,
            snapshot_date,
            context_arm,
            exp3_focus_score,
            exp4_diagnostic_score,
            total_tokens,
            latency_ms,
            estimated_cost_usd,
            parse_ok,
            finish_reason,
            resolved_model
        FROM experiment_model_answers
        WHERE {where_clause}
        ORDER BY {sort} {order_sql} {nulls}, run_id, task_index
        OFFSET %s LIMIT %s
    """
    try:
        with cursor() as cur:
            cur.execute(count_sql, params)
            total_row = cur.fetchone()
            total = int(total_row["total"]) if total_row else 0
            cur.execute(data_sql, [*params, offset, page_size])
            rows = cur.fetchall()
        return {
            "page": page,
            "page_size": page_size,
            "total": total,
            "items": jsonable_encoder(rows),
        }
    except OperationalError as exc:
        raise HTTPException(
            status_code=503,
            detail={"error": "database_unavailable", "message": str(exc)},
        ) from exc


@router.get("/answers/detail")
def answer_detail(
    run_id: Annotated[str, Query()],
    task_index: Annotated[int, Query(ge=0)],
) -> dict[str, Any]:
    sql = """
        SELECT
            run_id,
            task_index,
            task_id,
            patient_id,
            snapshot_date,
            context_arm,
            resolved_model,
            requested_model,
            provider,
            finish_reason,
            parse_ok,
            latency_ms,
            total_tokens,
            input_tokens,
            output_tokens,
            reasoning_tokens,
            estimated_cost_usd,
            exp3_focus_score,
            exp4_diagnostic_score,
            future_issue_recall,
            history_relevance_recall,
            grounded_evidence_rate,
            hallucination_rate,
            raw_text,
            parsed_json,
            score_json,
            usage_json
        FROM experiment_model_answers
        WHERE run_id = %s AND task_index = %s
    """
    try:
        with cursor() as cur:
            cur.execute(sql, (run_id, task_index))
            row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="answer_not_found")
        return jsonable_encoder(row)
    except OperationalError as exc:
        raise HTTPException(
            status_code=503,
            detail={"error": "database_unavailable", "message": str(exc)},
        ) from exc
    except ProgrammingError as exc:
        raise HTTPException(
            status_code=400,
            detail={"error": "query_error", "message": str(exc)},
        ) from exc


@router.get("/source-chart/{patient_id}")
def source_chart(patient_id: str) -> dict[str, Any]:
    """Return original Synthea FHIR chart data for one dashboard patient.

    The response is deliberately read-only and file-backed. It lets reviewers
    compare Exp 3 model answers against the source patient bundle without
    changing experiment generation, retrieval, or scoring behavior.
    """

    source_root = synthea_source_root_path()
    bundle_path = _source_chart_patient_index().get(patient_id)
    if not bundle_path:
        return {
            "patient_id": patient_id,
            "source_root": str(source_root),
            "source_status": "not_found",
            "bundle_path": None,
            "chart": None,
            "bundle_meta": None,
        }

    payload = _load_json_file(Path(bundle_path))
    if not isinstance(payload, dict):
        return {
            "patient_id": patient_id,
            "source_root": str(source_root),
            "source_status": "unreadable",
            "bundle_path": bundle_path,
            "chart": None,
            "bundle_meta": None,
        }

    entries = payload.get("entry")
    return {
        "patient_id": patient_id,
        "source_root": str(source_root),
        "source_status": "matched",
        "bundle_path": bundle_path,
        "chart": _render_source_chart(payload),
        "bundle_meta": {
            "resourceType": payload.get("resourceType"),
            "id": payload.get("id"),
            "type": payload.get("type"),
            "entry_count": len(entries) if isinstance(entries, list) else 0,
        },
        "raw_bundle": payload,
    }


@router.get("/answers/review")
def answer_review(
    run_id: Annotated[str, Query()],
    task_index: Annotated[int, Query(ge=1)],
) -> dict[str, Any]:
    """Return the chart-review bundle for one model answer.

    The answer table is intentionally compact, so this endpoint joins the
    answer row with the original Exp 3 task fixture and, for future runs, the
    exact context packet/prompt persisted in the result JSON. Existing retrieval
    runs that predate context persistence will still show task chart and gold
    key data, but their exact retrieved context is marked unavailable.
    """

    sql = """
        SELECT
            run_id,
            source_file,
            task_index,
            task_id,
            patient_id,
            snapshot_date,
            context_arm,
            resolved_model,
            requested_model,
            provider,
            finish_reason,
            parse_ok,
            latency_ms,
            total_tokens,
            input_tokens,
            output_tokens,
            reasoning_tokens,
            estimated_cost_usd,
            exp3_focus_score,
            exp4_diagnostic_score,
            future_issue_recall,
            history_relevance_recall,
            grounded_evidence_rate,
            hallucination_rate,
            raw_text,
            parsed_json,
            score_json,
            usage_json
        FROM experiment_model_answers
        WHERE run_id = %s AND task_index = %s
    """
    try:
        with cursor() as cur:
            cur.execute(sql, (run_id, task_index))
            answer = cur.fetchone()
        if not answer:
            raise HTTPException(status_code=404, detail="answer_not_found")
    except OperationalError as exc:
        raise HTTPException(
            status_code=503,
            detail={"error": "database_unavailable", "message": str(exc)},
        ) from exc

    answer_dict = jsonable_encoder(answer)
    task = _find_task_fixture(str(answer_dict.get("task_id", "")))
    result_task = _find_result_task(str(answer_dict.get("source_file", "")), task_index)

    context_packet = result_task.get("context_packet") if isinstance(result_task, dict) else None
    prompt = result_task.get("prompt") if isinstance(result_task, dict) else None
    return {
        "answer": answer_dict,
        "task": task,
        "task_file": task.get("_task_file") if task else None,
        "chart_snapshot": task.get("chart_snapshot") if task else None,
        "full_raw_chart_until_visit": task.get("full_raw_chart_until_visit") if task else None,
        "full_raw_chart_until_anchor": task.get("full_raw_chart_until_anchor") if task else None,
        "ground_truth": task.get("ground_truth") if task else None,
        "context_packet": context_packet,
        "prompt": prompt,
        "context_status": (
            "exact_context_available"
            if context_packet is not None
            else "exact_context_not_persisted_for_this_run"
        ),
    }


@router.get("/poor-tasks")
def poor_tasks(
    limit: Annotated[int, Query(ge=1, le=200)] = 25,
) -> list[dict[str, Any]]:
    sql = """
        SELECT
            run_id,
            task_index,
            task_id,
            patient_id,
            context_arm,
            exp3_focus_score,
            exp4_diagnostic_score,
            future_issue_recall,
            grounded_evidence_rate,
            hallucination_rate,
            total_tokens,
            latency_ms,
            parse_ok,
            finish_reason
        FROM experiment_model_answers
        WHERE exp3_focus_score IS NOT NULL
        ORDER BY exp3_focus_score ASC NULLS LAST
        LIMIT %s
    """
    try:
        with cursor() as cur:
            cur.execute(sql, (limit,))
            rows = cur.fetchall()
        return jsonable_encoder(rows)
    except OperationalError as exc:
        raise HTTPException(
            status_code=503,
            detail={"error": "database_unavailable", "message": str(exc)},
        ) from exc


@router.get("/tasks/{task_id}/by-arm")
def task_by_arm(task_id: str) -> list[dict[str, Any]]:
    sql = """
        SELECT
            run_id,
            task_index,
            context_arm,
            exp3_focus_score,
            exp4_diagnostic_score,
            total_tokens,
            latency_ms,
            parsed_json
        FROM experiment_model_answers
        WHERE task_id = %s
        ORDER BY context_arm, run_id
    """
    try:
        with cursor() as cur:
            cur.execute(sql, (task_id,))
            rows = cur.fetchall()
        return jsonable_encoder(rows)
    except OperationalError as exc:
        raise HTTPException(
            status_code=503,
            detail={"error": "database_unavailable", "message": str(exc)},
        ) from exc
    except ProgrammingError as exc:
        raise HTTPException(
            status_code=400,
            detail={"error": "query_error", "message": str(exc)},
        ) from exc
