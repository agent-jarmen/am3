"""Experiment 3 runner for pre-visit clinical focus.

This is the first executable entrypoint for the `Exp 3` benchmark family. The
goal of this version is not to finish the full benchmark in one jump. Instead,
it establishes the real model-execution path, artifact shape, and smoke-test
surface that later task generation and scoring can rely on.

Current capabilities:
    - run a built-in smoke task against OpenCode Go / Kimi K2.6
    - run a generic task file if it already contains chart snapshots
    - persist raw provider payloads and normalized usage telemetry

Expected future extensions:
    - deterministic task generation wired from `qa_generator.py`
    - retrieval-arm specific context packet builders
    - automatic scoring against future-window answer keys
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(_REPO_ROOT))
sys.path.insert(0, str(_REPO_ROOT / "src"))

try:
    from experiments.healthcare.clinical_reasoning_runner import (
        DEFAULT_OPENCODEGO_MODEL,
        OpenCodeGoClient,
        build_exp3_system_prompt,
        build_exp3_user_prompt,
    )
    from experiments.healthcare.exp3_retrieval_context import (
        SUPPORTED_RETRIEVAL_ARMS,
        build_exp3_retrieval_context,
        build_neo4j_connection,
        load_env_file,
        load_selected_env_keys,
    )
except ModuleNotFoundError:
    # Support direct script execution from the repo root, where Python places
    # `experiments/healthcare` on `sys.path` instead of the repository root.
    from clinical_reasoning_runner import (  # type: ignore
        DEFAULT_OPENCODEGO_MODEL,
        OpenCodeGoClient,
        build_exp3_system_prompt,
        build_exp3_user_prompt,
    )
    from exp3_retrieval_context import (  # type: ignore
        SUPPORTED_RETRIEVAL_ARMS,
        build_exp3_retrieval_context,
        build_neo4j_connection,
        load_env_file,
        load_selected_env_keys,
    )

logger = logging.getLogger(__name__)


def _configure_logging(verbose: bool) -> None:
    """Set up CLI logging for smoke runs and future benchmark runs."""

    logging.basicConfig(
        level=logging.INFO if verbose else logging.WARNING,
        format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    )


def _build_smoke_task() -> dict[str, Any]:
    """Create a tiny synthetic task that exercises the full model path.

    The smoke task is deliberately simple. It exists to prove:
        - env loading works
        - OpenCode Go auth works
        - Kimi returns parseable JSON
        - we can capture usage telemetry and save artifacts
    """

    return {
        "task_id": "exp3_smoke_primary_care_visit",
        "patient_id": "smoke-patient-001",
        "snapshot_date": "2025-01-15",
        "chart_snapshot": {
            "conditions": [
                {"description": "Type 2 diabetes mellitus", "status": "active", "date": "2022-07-11"},
                {"description": "Hypertension", "status": "active", "date": "2021-03-02"},
            ],
            "active_medications": [
                {"description": "Metformin", "start": "2022-07-11"},
                {"description": "Amlodipine", "start": "2021-03-02"},
            ],
            "recent_observations": [
                {"description": "Hemoglobin A1c", "value": 9.4, "unit": "%", "date": "2024-12-20"},
                {"description": "Systolic Blood Pressure", "value": 152, "unit": "mmHg", "date": "2025-01-04"},
            ],
            "recent_encounters": [
                {"description": "Outpatient encounter", "date": "2025-01-15"},
                {"description": "Primary care follow-up", "date": "2024-09-18"},
            ],
            "recent_procedures": [],
        },
    }


def _load_tasks(tasks_file: Path | None, smoke: bool) -> list[dict[str, Any]]:
    """Load a task list from disk or synthesize the built-in smoke task."""

    if smoke or tasks_file is None:
        return [_build_smoke_task()]

    payload = json.loads(tasks_file.read_text(encoding="utf-8"))
    if isinstance(payload, dict) and "tasks" in payload:
        tasks = payload["tasks"]
    elif isinstance(payload, list):
        tasks = payload
    else:
        raise ValueError(
            "Exp 3 tasks file must be a JSON list or an object with a top-level 'tasks' list."
        )

    if not isinstance(tasks, list):
        raise ValueError("Exp 3 tasks payload did not contain a task list.")

    return tasks


def _run_task(
    client: OpenCodeGoClient,
    task: dict[str, Any],
    *,
    temperature: float,
    max_tokens: int,
    compact_prompt: bool,
    context_arm: str,
    retrieved_context: dict[str, Any] | None = None,
    retrieval_metrics: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run one Exp 3 task through the fixed-context or retrieval-context path."""

    chart_packet = retrieved_context if retrieved_context is not None else task.get(context_arm)
    if chart_packet is None:
        raise ValueError(
            f"Task {task.get('task_id')} does not contain context arm {context_arm!r}."
        )
    snapshot_date = task.get("snapshot_date")
    system_prompt = build_exp3_system_prompt()
    user_prompt = build_exp3_user_prompt(
        chart_packet,
        snapshot_date,
        compact=compact_prompt,
        context_arm=context_arm,
    )
    response = client.complete_structured_json(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        temperature=temperature,
        max_tokens=max_tokens,
    )

    return {
        "task_id": task.get("task_id"),
        "patient_id": task.get("patient_id"),
        "snapshot_date": snapshot_date,
        "context_arm": context_arm,
        "context_chars": len(json.dumps(chart_packet, separators=(",", ":"), sort_keys=True)),
        "context_packet": chart_packet,
        "prompt": {
            "system": system_prompt,
            "user": user_prompt,
        },
        "retrieval_metrics": retrieval_metrics or {},
        "result": response.to_dict(),
    }


def _write_artifact(output_dir: Path, run_payload: dict[str, Any], *, smoke: bool) -> Path:
    """Persist the run artifact in the standard healthcare results folder."""

    output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    prefix = "exp3_smoke" if smoke else "exp3_previsit_focus"
    output_path = output_dir / f"{prefix}_{timestamp}.json"
    output_path.write_text(json.dumps(run_payload, indent=2), encoding="utf-8")
    return output_path


def main() -> None:
    """Run the first executable Exp 3 baseline or a smoke subset."""

    parser = argparse.ArgumentParser(description="Run Exp 3 pre-visit clinical focus.")
    parser.add_argument(
        "--env-file",
        default="experiments/healthcare/.env",
        help="Healthcare env file containing OpenCode Go credentials.",
    )
    parser.add_argument(
        "--tasks-file",
        help="Optional JSON file containing pre-built Exp 3 tasks.",
    )
    parser.add_argument(
        "--output-dir",
        default="experiments/healthcare/results",
        help="Directory where Exp 3 result artifacts should be written.",
    )
    parser.add_argument(
        "--model",
        default=DEFAULT_OPENCODEGO_MODEL,
        help="OpenCode Go model id to request.",
    )
    parser.add_argument(
        "--reasoning-effort",
        default="low",
        help="Reasoning effort to send to OpenCode Go.",
    )
    parser.add_argument(
        "--temperature",
        type=float,
        default=0.1,
        help="Generation temperature for the fixed benchmark model.",
    )
    parser.add_argument(
        "--max-tokens",
        type=int,
        default=1200,
        help="Maximum completion tokens for one task response.",
    )
    parser.add_argument(
        "--context-arm",
        default="curated_snapshot_oracle",
        choices=[
            "curated_snapshot_oracle",
            "full_raw_chart_until_visit",
            *sorted(SUPPORTED_RETRIEVAL_ARMS),
        ],
        help=(
            "Which context arm to send to the model. Fixed arms read from the "
            "task file; retrieval arms build context from Neo4j/vector/temporal."
        ),
    )
    parser.add_argument(
        "--project-id",
        default="synthea-scale-mid-fhirfix",
        help="Healthcare corpus project_id used in Neo4j and temporal retrieval.",
    )
    parser.add_argument(
        "--graph-limit",
        type=int,
        default=40,
        help="Max graph rows to include for graph-based Exp 3 retrieval arms.",
    )
    parser.add_argument(
        "--vector-top-k",
        type=int,
        default=40,
        help="Max vector rows to retrieve for vector-based Exp 3 arms.",
    )
    parser.add_argument(
        "--vector-min-score",
        type=float,
        default=0.0,
        help="Minimum vector similarity score for vector-based Exp 3 arms.",
    )
    parser.add_argument(
        "--temporal-half-life-hours",
        type=float,
        default=168.0,
        help="Temporal half-life used by temporal Exp 3 arms.",
    )
    parser.add_argument(
        "--temporal-max-edges",
        type=int,
        default=40,
        help="Max temporal edges to include for temporal Exp 3 arms.",
    )
    parser.add_argument(
        "--rerank-candidate-limit",
        type=int,
        default=60,
        help="How many retrieved context snippets to send to the reranker.",
    )
    parser.add_argument(
        "--rerank-return-limit",
        type=int,
        default=24,
        help="How many reranked context snippets to keep.",
    )
    parser.add_argument(
        "--task-limit",
        type=int,
        help="Optional cap on the number of tasks to execute.",
    )
    parser.add_argument(
        "--smoke",
        action="store_true",
        help="Run the built-in smoke task instead of a real task file.",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable info-level logging.",
    )
    args = parser.parse_args()

    _configure_logging(verbose=args.verbose)
    # The repo-root `.env` can overlap with healthcare experiment settings, so
    # import only temporal bridge keys from it. The healthcare `.env` remains
    # the source for model credentials and benchmark-specific service settings.
    load_selected_env_keys(
        ".env",
        {
            "STDB_BINDINGS_MODULE",
            "STDB_URI",
            "STDB_MODULE_NAME",
            "STDB_TOKEN",
        },
    )
    load_env_file(args.env_file)

    effective_reasoning_effort = args.reasoning_effort
    if args.smoke and effective_reasoning_effort == "low":
        # Smoke mode is a provider health check first. Defaulting to `none`
        # avoids the common Kimi behavior where a compact smoke prompt still
        # spends the whole budget on reasoning and returns no final content.
        effective_reasoning_effort = "none"
        logger.info("Smoke mode overriding reasoning_effort=low to reasoning_effort=none")

    client = OpenCodeGoClient.from_env(
        env_file=args.env_file,
        model=args.model,
        reasoning_effort=effective_reasoning_effort,
    )
    tasks = _load_tasks(Path(args.tasks_file) if args.tasks_file else None, args.smoke)
    requested_context_arm = args.context_arm
    context_arm = "chart_snapshot" if requested_context_arm == "curated_snapshot_oracle" else requested_context_arm
    if args.task_limit is not None:
        tasks = tasks[: args.task_limit]

    logger.info("Running Exp 3 on %s tasks", len(tasks))

    retrieval_conn = None
    temporal_bridge = None
    if requested_context_arm in SUPPORTED_RETRIEVAL_ARMS:
        retrieval_conn = build_neo4j_connection()
        if "temporal" in requested_context_arm:
            from agentic_memory.temporal.bridge import TemporalBridge

            temporal_bridge = TemporalBridge()

    task_results: list[dict[str, Any]] = []
    try:
        for index, task in enumerate(tasks, start=1):
            task_id = task.get("task_id", f"task_{index}")
            logger.info("Running Exp 3 task %s/%s id=%s", index, len(tasks), task_id)

            retrieved_context = None
            retrieval_metrics: dict[str, Any] = {}
            if requested_context_arm in SUPPORTED_RETRIEVAL_ARMS:
                if retrieval_conn is None:
                    raise RuntimeError("Retrieval arm requested but Neo4j connection was not initialized.")
                retrieval = build_exp3_retrieval_context(
                    conn=retrieval_conn,
                    task=task,
                    arm=requested_context_arm,
                    project_id=args.project_id,
                    bridge=temporal_bridge,
                    graph_limit=args.graph_limit,
                    vector_top_k=args.vector_top_k,
                    vector_min_score=args.vector_min_score,
                    temporal_max_edges=args.temporal_max_edges,
                    temporal_half_life_hours=args.temporal_half_life_hours,
                    rerank_candidate_limit=args.rerank_candidate_limit,
                    rerank_return_limit=args.rerank_return_limit,
                )
                retrieved_context = retrieval.context
                retrieval_metrics = retrieval.metrics

            task_result = _run_task(
                client,
                task,
                temperature=args.temperature,
                max_tokens=args.max_tokens,
                compact_prompt=args.smoke,
                context_arm=context_arm,
                retrieved_context=retrieved_context,
                retrieval_metrics=retrieval_metrics,
            )
            task_results.append(task_result)
            logger.info(
                (
                    "Completed task id=%s parse_ok=%s latency_ms=%s "
                    "total_tokens=%s retrieved_items=%s"
                ),
                task_id,
                task_result["result"]["parse_ok"],
                task_result["result"]["latency_ms"],
                task_result["result"]["usage"]["total_tokens"],
                task_result.get("retrieval_metrics", {}).get("retrieved_item_count", ""),
            )
    finally:
        if retrieval_conn is not None:
            retrieval_conn.close()

    run_payload = {
        "experiment": "exp3_previsit_focus",
        "smoke": args.smoke,
        "requested_model": args.model,
        "reasoning_effort": effective_reasoning_effort,
        "context_arm": requested_context_arm,
        "project_id": args.project_id,
        "n_tasks": len(task_results),
        "results": task_results,
    }
    output_path = _write_artifact(Path(args.output_dir), run_payload, smoke=args.smoke)
    logger.warning("Exp 3 results written to %s", output_path)
    print(output_path)


if __name__ == "__main__":
    main()
