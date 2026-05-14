"""Score healthcare experiment artifacts and refresh the dashboard database.

This script is the Hetzner-local post-run step for healthcare experiments.
The VM is the canonical host for experiment results and for the dashboard
Postgres database, so Windows should not be in the critical path.

What it does:
    1. Finds unscored Exp 3 generation artifacts in `experiments/healthcare/results`.
    2. Scores each raw Exp 3 artifact with `score_exp3_results.py`.
    3. Regenerates normalized dashboard CSV files.
    4. Loads those CSV files into the Hetzner-local Postgres dashboard DB.

Typical use on Hetzner:
    cd /root/agentic-memory
    python3 experiments/healthcare/dashboard/refresh_dashboard.py
"""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

DEFAULT_DATABASE_URL = "postgresql://healthcare:healthcare@127.0.0.1:5432/healthcare_experiments"


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments."""

    parser = argparse.ArgumentParser(
        description="Score healthcare results and refresh dashboard Postgres.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "--results-dir",
        default="experiments/healthcare/results",
        help="Directory containing healthcare result JSON files.",
    )
    parser.add_argument(
        "--tasks-file",
        default="experiments/healthcare/tasks/exp3_tasks_mid_fhirfix_rawbaseline.json",
        help="Exp 3 task file with deterministic answer keys.",
    )
    parser.add_argument(
        "--generated-dir",
        default="experiments/healthcare/dashboard/generated",
        help="Dashboard normalized output directory.",
    )
    parser.add_argument(
        "--result-file",
        action="append",
        default=[],
        help=(
            "Optional completed result JSON bundle to stage into results-dir "
            "before scoring/normalizing. Can be passed multiple times."
        ),
    )
    parser.add_argument(
        "--refresh-summary",
        default="",
        help=(
            "Path for the refresh summary JSON. Defaults to "
            "<generated-dir>/refresh_summary.json."
        ),
    )
    parser.add_argument(
        "--database-url",
        default=DEFAULT_DATABASE_URL,
        help="Postgres URL for the dashboard database.",
    )
    parser.add_argument(
        "--skip-db",
        action="store_true",
        help="Score and normalize only; do not load Postgres.",
    )
    return parser.parse_args()


def _run(command: list[str]) -> None:
    """Run one subprocess and fail fast with the original command visible."""

    print("+", " ".join(command), flush=True)
    subprocess.run(command, check=True)


def _hash_file(path: Path) -> str | None:
    """Return a SHA-256 hash for a small/medium metadata file."""

    if not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _file_summary(path: Path) -> dict[str, Any]:
    """Return stable metadata for a file path, even when absent."""

    if not path.exists():
        return {
            "path": str(path),
            "exists": False,
            "size_bytes": None,
            "modified_at": None,
            "sha256": None,
        }
    stat = path.stat()
    return {
        "path": str(path),
        "exists": True,
        "size_bytes": stat.st_size,
        "modified_at": datetime.fromtimestamp(stat.st_mtime, tz=UTC).isoformat(),
        "sha256": _hash_file(path),
    }


def _stage_result_files(result_files: list[str], results_dir: Path) -> list[dict[str, Any]]:
    """Copy explicit completed result bundles into the canonical results dir.

    Experiment runners and notebooks may finish with a JSON bundle outside
    ``experiments/healthcare/results``. Staging those files here lets operators
    run one refresh command instead of copying artifacts by hand and then
    remembering to normalize/load separately.
    """

    staged: list[dict[str, Any]] = []
    results_dir.mkdir(parents=True, exist_ok=True)
    for item in result_files:
        source = Path(item).expanduser()
        if not source.is_file():
            raise FileNotFoundError(f"--result-file does not exist: {source}")
        destination = results_dir / source.name
        if source.resolve() != destination.resolve():
            shutil.copy2(source, destination)
            action = "copied"
        else:
            action = "already_in_results_dir"
        staged.append(
            {
                "source": str(source),
                "destination": str(destination),
                "action": action,
                "sha256": _hash_file(destination),
            }
        )
    return staged


def _is_exp3_raw_result(path: Path) -> bool:
    """Return True when a file is an unscored Exp 3 generation artifact."""

    if path.name.endswith("_scored.json"):
        return False
    if not path.name.startswith("exp3_previsit_focus_"):
        return False
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return False
    return payload.get("experiment") == "exp3_previsit_focus" and isinstance(payload.get("results"), list)


def score_unscored_exp3_results(results_dir: Path, tasks_file: Path) -> list[Path]:
    """Score every Exp 3 raw result that does not already have a scored copy."""

    scored_paths: list[Path] = []
    for path in sorted(results_dir.glob("exp3_previsit_focus_*.json")):
        if not _is_exp3_raw_result(path):
            continue
        scored_path = path.with_name(path.stem + "_scored.json")
        if scored_path.exists():
            continue
        _run(
            [
                sys.executable,
                "experiments/healthcare/score_exp3_results.py",
                "--tasks-file",
                str(tasks_file),
                "--results-file",
                str(path),
            ]
        )
        scored_paths.append(scored_path)
    return scored_paths


def _load_json(path: Path) -> dict[str, Any] | None:
    """Load a JSON object when present; return None on missing/malformed."""

    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return value if isinstance(value, dict) else None


def write_refresh_summary(
    *,
    summary_path: Path,
    results_dir: Path,
    generated_dir: Path,
    tasks_file: Path,
    staged_files: list[dict[str, Any]],
    scored_files: list[Path],
    manifest: dict[str, Any] | None,
    db_counts: dict[str, Any] | None,
    skip_db: bool,
) -> dict[str, Any]:
    """Write the durable post-run dashboard refresh summary.

    ``manifest.json`` describes the normalized CSV projection. This summary
    describes the whole refresh action: inputs staged, Exp 3 files scored,
    normalized rows generated, Postgres rows loaded, and INFO.md/source-chart
    metadata visible to the dashboard.
    """

    info_path = Path("experiments/healthcare/dashboard/INFO.md")
    source_chart_index = generated_dir / "source_chart_index.json"
    source_chart_payload = _load_json(source_chart_index) or {}
    summary = {
        "refreshed_at": datetime.now(UTC).isoformat(),
        "results_dir": str(results_dir),
        "generated_dir": str(generated_dir),
        "tasks_file": _file_summary(tasks_file),
        "staged_result_files": staged_files,
        "scored_result_files": [str(path) for path in scored_files],
        "skip_db": skip_db,
        "db_load_counts": db_counts,
        "normalization_manifest": manifest,
        "info_md": _file_summary(info_path),
        "source_chart_index": {
            **_file_summary(source_chart_index),
            "patient_count": source_chart_payload.get("patient_count"),
            "source_root": source_chart_payload.get("source_root"),
        },
    }
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    return summary


def main() -> int:
    """Run the full dashboard refresh."""

    args = parse_args()
    results_dir = Path(args.results_dir)
    tasks_file = Path(args.tasks_file)
    generated_dir = Path(args.generated_dir)
    summary_path = Path(args.refresh_summary) if args.refresh_summary else generated_dir / "refresh_summary.json"

    staged_files = _stage_result_files(args.result_file, results_dir)
    scored = score_unscored_exp3_results(results_dir, tasks_file)
    print(f"Scored {len(scored)} new Exp 3 result file(s).")

    _run(
        [
            sys.executable,
            "experiments/healthcare/dashboard/normalize_results.py",
            "--results-dir",
            str(results_dir),
            "--output-dir",
            str(generated_dir),
        ]
    )
    manifest = _load_json(generated_dir / "manifest.json")

    db_counts: dict[str, Any] | None = None
    if not args.skip_db:
        # Import directly as a Python function so the refresh summary can record
        # the exact row counts loaded into the dashboard database.
        from experiments.healthcare.dashboard.load_postgres import load_dashboard_rows

        print(
            "+",
            sys.executable,
            "experiments/healthcare/dashboard/load_postgres.py",
            "--database-url",
            args.database_url,
            "--input-dir",
            str(generated_dir),
            flush=True,
        )
        db_counts = load_dashboard_rows(
            database_url=args.database_url,
            input_dir=generated_dir,
            schema_file=Path("experiments/healthcare/dashboard/postgres_schema.sql"),
        )
        print(json.dumps(db_counts, indent=2), flush=True)
    else:
        print("Skipping Postgres load because --skip-db was set.", flush=True)

    summary = write_refresh_summary(
        summary_path=summary_path,
        results_dir=results_dir,
        generated_dir=generated_dir,
        tasks_file=tasks_file,
        staged_files=staged_files,
        scored_files=scored,
        manifest=manifest,
        db_counts=db_counts,
        skip_db=args.skip_db,
    )
    print(f"Wrote refresh summary: {summary_path}")
    print(
        json.dumps(
            {
                "refreshed_at": summary["refreshed_at"],
                "run_count": (manifest or {}).get("run_count"),
                "task_count": (manifest or {}).get("task_count"),
                "model_answer_count": (manifest or {}).get("model_answer_count"),
                "db_load_counts": db_counts,
            },
            indent=2,
        )
    )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
