"""Publish finished healthcare result bundles into the Hetzner dashboard.

Run this script from the Hetzner experiment checkout after an experiment runner
has finished writing one or more JSON result bundles. It is deliberately local
to the VM: there is no SSH, no Windows copy step, and no attempt to recreate the
dashboard database anywhere except the Hetzner host.

The script is a thin operational wrapper around ``refresh_dashboard.py``. It
adds a concrete handoff command and a durable publish summary while preserving
the existing refresh helper as the source of truth for:

* staging bundles into ``experiments/healthcare/results``
* scoring unscored Exp 3 artifacts
* regenerating normalized dashboard CSV and manifest files
* loading the Hetzner-local Postgres dashboard database
* writing ``dashboard/generated/refresh_summary.json``

Typical Hetzner use:
    cd /root/agentic-memory
    python3 experiments/healthcare/dashboard/publish_result_bundle.py \
        --result-file experiments/healthcare/results/my_finished_run.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
CANONICAL_HETZNER_REPO = Path("/root/agentic-memory")
DEFAULT_RESULTS_DIR = Path("experiments/healthcare/results")
DEFAULT_GENERATED_DIR = Path("experiments/healthcare/dashboard/generated")
DEFAULT_PUBLISH_SUMMARY_DIR = DEFAULT_GENERATED_DIR / "publish_summaries"
REFRESH_SCRIPT = Path("experiments/healthcare/dashboard/refresh_dashboard.py")
REFRESH_SUMMARY = DEFAULT_GENERATED_DIR / "refresh_summary.json"


def parse_args() -> argparse.Namespace:
    """Parse the Hetzner-local publish command."""

    parser = argparse.ArgumentParser(
        description=(
            "Publish finished healthcare result JSON bundles into the "
            "Hetzner-local dashboard refresh path."
        ),
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "--result-file",
        action="append",
        default=[],
        help=(
            "Finished result JSON bundle to publish. Can be passed multiple "
            "times. Relative paths are resolved from the current repo checkout."
        ),
    )
    parser.add_argument(
        "--results-dir",
        default=str(DEFAULT_RESULTS_DIR),
        help="Canonical result directory consumed by refresh_dashboard.py.",
    )
    parser.add_argument(
        "--generated-dir",
        default=str(DEFAULT_GENERATED_DIR),
        help="Dashboard generated artifact directory.",
    )
    parser.add_argument(
        "--summary-file",
        default="",
        help=(
            "Durable publish summary path. Defaults to "
            "dashboard/generated/publish_summaries/publish_<timestamp>.json."
        ),
    )
    parser.add_argument(
        "--skip-db",
        action="store_true",
        help="Pass --skip-db through to refresh_dashboard.py.",
    )
    parser.add_argument(
        "--prepare-only",
        action="store_true",
        help="Write the publish summary and exact refresh command without running it.",
    )
    parser.add_argument(
        "--allow-non-hetzner",
        action="store_true",
        help=(
            "Allow execution outside /root/agentic-memory. Intended only for "
            "local smoke checks; production dashboard refreshes should run on Hetzner."
        ),
    )
    return parser.parse_args()


def _repo_path(path_text: str) -> Path:
    """Resolve a path from the current checkout unless it is already absolute."""

    path = Path(path_text).expanduser()
    if not path.is_absolute():
        path = REPO_ROOT / path
    return path.resolve()


def _hash_file(path: Path) -> str:
    """Return a SHA-256 digest for durable result-bundle identification."""

    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _load_json_object(path: Path) -> dict[str, Any] | None:
    """Load a JSON object when present and well-formed."""

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


def _result_summary(path: Path, results_dir: Path) -> dict[str, Any]:
    """Collect publish-facing metadata for one finished result bundle."""

    if not path.is_file():
        raise FileNotFoundError(f"--result-file does not exist: {path}")
    if path.suffix.lower() != ".json":
        raise ValueError(f"--result-file must point at a JSON bundle: {path}")

    payload = _load_json_object(path)
    if payload is None:
        raise ValueError(f"--result-file is not a JSON object: {path}")

    metadata = payload.get("metadata") if isinstance(payload.get("metadata"), dict) else {}
    experiment = metadata.get("experiment") or payload.get("experiment")
    results = payload.get("results")
    if not experiment or not isinstance(results, list):
        raise ValueError(
            "--result-file must look like a dashboard experiment result with "
            f"experiment identity and a results list: {path}"
        )

    stat = path.stat()
    return {
        "path": str(path),
        "name": path.name,
        "sha256": _hash_file(path),
        "size_bytes": stat.st_size,
        "modified_at": datetime.fromtimestamp(stat.st_mtime, tz=UTC).isoformat(),
        "experiment": experiment,
        "result_count": len(results),
        "already_in_results_dir": path.parent.resolve() == results_dir.resolve(),
    }


def _timestamp() -> str:
    """Return a filename-safe UTC timestamp."""

    return datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")


def _build_refresh_command(
    *,
    result_files: list[Path],
    results_dir: Path,
    generated_dir: Path,
    skip_db: bool,
) -> list[str]:
    """Build the local Hetzner refresh command this wrapper will run."""

    command = [
        sys.executable,
        str(REFRESH_SCRIPT),
        "--results-dir",
        str(results_dir),
        "--generated-dir",
        str(generated_dir),
    ]
    for result_file in result_files:
        command.extend(["--result-file", str(result_file)])
    if skip_db:
        command.append("--skip-db")
    return command


def _write_summary(path: Path, summary: dict[str, Any]) -> None:
    """Write the durable publish summary used for operator handoff context."""

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8")


def _run_refresh(command: list[str]) -> subprocess.CompletedProcess[str]:
    """Run refresh_dashboard.py and capture enough output for the summary."""

    print("+", " ".join(command), flush=True)
    return subprocess.run(
        command,
        check=True,
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
    )


def _require_hetzner_checkout(allow_non_hetzner: bool) -> None:
    """Guard against accidentally treating a Windows checkout as the dashboard host."""

    if allow_non_hetzner:
        return
    if platform.system().lower() == "windows" or REPO_ROOT != CANONICAL_HETZNER_REPO:
        raise SystemExit(
            "This publish command is intended to run on the Hetzner checkout at "
            "/root/agentic-memory. Re-run it there, or pass --allow-non-hetzner "
            "only for local smoke checks."
        )


def main() -> int:
    """Publish result bundles into the Hetzner dashboard refresh path."""

    args = parse_args()
    if not args.result_file:
        raise SystemExit("Pass at least one --result-file JSON bundle to publish.")

    _require_hetzner_checkout(args.allow_non_hetzner)

    publish_id = _timestamp()
    results_dir = _repo_path(args.results_dir)
    generated_dir = _repo_path(args.generated_dir)
    summary_path = (
        _repo_path(args.summary_file)
        if args.summary_file
        else REPO_ROOT / DEFAULT_PUBLISH_SUMMARY_DIR / f"publish_{publish_id}.json"
    )
    result_files = [_repo_path(item) for item in args.result_file]
    try:
        result_summaries = [_result_summary(path, results_dir) for path in result_files]
    except (FileNotFoundError, ValueError) as exc:
        raise SystemExit(str(exc)) from exc
    refresh_command = _build_refresh_command(
        result_files=result_files,
        results_dir=results_dir,
        generated_dir=generated_dir,
        skip_db=args.skip_db,
    )

    refresh_completed = False
    refresh_returncode: int | None = None
    refresh_stdout = ""
    refresh_stderr = ""
    refresh_error = ""
    if not args.prepare_only:
        try:
            completed = _run_refresh(refresh_command)
            refresh_completed = True
            refresh_returncode = completed.returncode
            refresh_stdout = completed.stdout
            refresh_stderr = completed.stderr
        except subprocess.CalledProcessError as exc:
            refresh_returncode = exc.returncode
            refresh_stdout = exc.stdout or ""
            refresh_stderr = exc.stderr or ""
            refresh_error = "refresh_dashboard_failed"
    else:
        print("Prepared publish command without running refresh_dashboard.py:", flush=True)
        print(" ".join(refresh_command), flush=True)

    refresh_summary_path = generated_dir / REFRESH_SUMMARY.name
    summary = {
        "publish_id": publish_id,
        "created_at": datetime.now(UTC).isoformat(),
        "repo_root": str(REPO_ROOT),
        "results_dir": str(results_dir),
        "generated_dir": str(generated_dir),
        "result_files": result_summaries,
        "refresh_command": refresh_command,
        "prepare_only": args.prepare_only,
        "skip_db": args.skip_db,
        "refresh_completed": refresh_completed,
        "refresh_returncode": refresh_returncode,
        "refresh_error": refresh_error,
        "refresh_stdout_tail": refresh_stdout[-4000:],
        "refresh_stderr_tail": refresh_stderr[-4000:],
        "refresh_summary_path": str(refresh_summary_path),
        "refresh_summary": _load_json_object(refresh_summary_path),
    }
    _write_summary(summary_path, summary)
    print(f"Wrote publish summary: {summary_path}", flush=True)

    if refresh_error:
        print("Dashboard publish failed; see the publish summary.", flush=True)
        return refresh_returncode or 1
    if refresh_completed:
        print("Dashboard publish completed.", flush=True)
    else:
        print("Dashboard publish was prepared but not run.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
