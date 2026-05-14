"""Run Exp 4 time-sliced diagnostic-suggestion tasks through fixed model arms.

Exp 4 keeps the answer model fixed and varies the chart context. This mirrors
Exp 3 operationally, but the prompt asks for diagnostic direction, short
differential, chart evidence, and next steps rather than pre-visit priorities.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))
if str(_REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT / "src"))

from experiments.healthcare.clinical_reasoning_runner import (  # noqa: E402
    DEFAULT_OPENCODEGO_MODEL,
    OpenCodeGoClient,
)
from experiments.healthcare.exp3_retrieval_context import (  # noqa: E402
    SUPPORTED_RETRIEVAL_ARMS,
    build_exp3_retrieval_context,
    build_neo4j_connection,
    load_env_file,
    load_selected_env_keys,
)


LOGGER = logging.getLogger("exp4_diagnostic_suggestion")
FIXED_CONTEXT_ARMS = {"chart_snapshot", "full_raw_chart_until_anchor"}
RUNNABLE_CONTEXT_ARMS = FIXED_CONTEXT_ARMS | SUPPORTED_RETRIEVAL_ARMS


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments for one Exp 4 model run."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", default="experiments/healthcare/.env")
    parser.add_argument("--tasks-file", required=True)
    parser.add_argument("--output-dir", default="experiments/healthcare/results")
    parser.add_argument("--model", default=DEFAULT_OPENCODEGO_MODEL)
    parser.add_argument("--reasoning-effort", default="low")
    parser.add_argument("--temperature", type=float, default=0.1)
    parser.add_argument("--max-tokens", type=int, default=1300)
    parser.add_argument("--context-arm", choices=sorted(RUNNABLE_CONTEXT_ARMS), required=True)
    parser.add_argument("--project-id", default="synthea-scale-mid-fhirfix")
    parser.add_argument("--graph-limit", type=int, default=50)
    parser.add_argument("--vector-top-k", type=int, default=50)
    parser.add_argument("--vector-min-score", type=float, default=0.0)
    parser.add_argument("--temporal-half-life-hours", type=float, default=168.0)
    parser.add_argument("--temporal-max-edges", type=int, default=50)
    parser.add_argument("--rerank-candidate-limit", type=int, default=70)
    parser.add_argument("--rerank-return-limit", type=int, default=28)
    parser.add_argument("--task-limit", type=int)
    parser.add_argument(
        "--skip-temporal-preflight",
        action="store_true",
        help=(
            "Skip the temporal retrieval smoke gate. This is intended only for "
            "legacy recovery runs; benchmark-valid temporal arms should not use it."
        ),
    )
    parser.add_argument("--verbose", action="store_true")
    return parser.parse_args()


def configure_logging(verbose: bool) -> None:
    """Configure operator-visible logging for long Hetzner runs."""

    logging.basicConfig(
        level=logging.INFO if verbose else logging.WARNING,
        format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
    )


def load_tasks(path: Path) -> list[dict[str, Any]]:
    """Load Exp 4 tasks from a JSON object with a top-level task list."""

    payload = json.loads(path.read_text(encoding="utf-8"))
    tasks = payload.get("tasks") if isinstance(payload, dict) else payload
    if not isinstance(tasks, list):
        raise ValueError("Exp 4 tasks file must contain a top-level task list.")
    return tasks


def build_exp4_system_prompt() -> str:
    """Return the fixed system prompt for Exp 4 diagnostic suggestion."""

    return (
        "You are a clinical reasoning assistant. Use only the provided patient "
        "chart context. Do not claim certainty. Return only valid JSON. Do not "
        "invent chart facts that are not present in the supplied context packet."
    )


def build_exp4_user_prompt(chart_packet: dict[str, Any], task: dict[str, Any]) -> str:
    """Build the Exp 4 user prompt for one chart-context packet."""

    serialized_packet = json.dumps(chart_packet, separators=(",", ":"), sort_keys=True)
    return (
        f"Snapshot date: {task.get('snapshot_date')}\n"
        f"Task: {task.get('question')}\n\n"
        "Return only valid JSON with these keys:\n"
        "- diagnostic_impression\n"
        "- differential_diagnoses\n"
        "- supporting_chart_evidence\n"
        "- recommended_next_steps\n"
        "- uncertainty_or_missing_info\n"
        "- brief_summary\n\n"
        "Keep each list to at most 4 concise items. If evidence is weak, say so.\n\n"
        f"Chart context packet:\n{serialized_packet}"
    )


def run_task(
    *,
    client: OpenCodeGoClient,
    task: dict[str, Any],
    context_arm: str,
    chart_packet: dict[str, Any],
    retrieval_metrics: dict[str, Any],
    temperature: float,
    max_tokens: int,
) -> dict[str, Any]:
    """Run one Exp 4 task and return the persisted task result shape."""

    system_prompt = build_exp4_system_prompt()
    user_prompt = build_exp4_user_prompt(chart_packet, task)
    response = client.complete_structured_json(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        temperature=temperature,
        max_tokens=max_tokens,
    )
    return {
        "task_id": task.get("task_id"),
        "patient_id": task.get("patient_id"),
        "snapshot_date": task.get("snapshot_date"),
        "context_arm": context_arm,
        "context_chars": len(json.dumps(chart_packet, separators=(",", ":"), sort_keys=True)),
        "context_packet": chart_packet,
        "prompt": {"system": system_prompt, "user": user_prompt},
        "retrieval_metrics": retrieval_metrics,
        "diagnosis_family": task.get("diagnosis_family"),
        "result": response.to_dict(),
    }


def write_artifact(output_dir: Path, payload: dict[str, Any]) -> Path:
    """Persist one Exp 4 run artifact in the shared healthcare results folder."""

    output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    output_path = output_dir / f"exp4_diagnostic_suggestion_{payload['context_arm']}_{timestamp}.json"
    output_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return output_path


def assert_temporal_preflight(
    *,
    conn: Any,
    bridge: Any,
    task: dict[str, Any],
    arm: str,
    project_id: str,
    graph_limit: int,
    vector_top_k: int,
    vector_min_score: float,
    temporal_max_edges: int,
    temporal_half_life_hours: float,
    rerank_candidate_limit: int,
    rerank_return_limit: int,
) -> None:
    """Fail fast when an Exp 4 temporal arm cannot retrieve temporal rows.

    Exp 4 compares chart-context arms by sending each context packet to an LLM.
    A broken temporal bridge can otherwise silently degrade a temporal arm into
    graph/vector-only context and burn model tokens while producing misleading
    benchmark results. This preflight runs the same retrieval path as the real
    arm on the first task, then requires temporal rows to be present before the
    expensive answer loop starts.
    """

    retrieval = build_exp3_retrieval_context(
        conn=conn,
        task=task,
        arm=arm,
        project_id=project_id,
        bridge=bridge,
        graph_limit=graph_limit,
        vector_top_k=vector_top_k,
        vector_min_score=vector_min_score,
        temporal_max_edges=temporal_max_edges,
        temporal_half_life_hours=temporal_half_life_hours,
        rerank_candidate_limit=rerank_candidate_limit,
        rerank_return_limit=rerank_return_limit,
    )
    metrics = retrieval.metrics
    temporal_error = metrics.get("temporal_error")
    temporal_available = metrics.get("temporal_available")
    temporal_item_count = float(metrics.get("temporal_item_count") or 0.0)

    if temporal_available is not True or temporal_error or temporal_item_count <= 0:
        raise RuntimeError(
            "Temporal preflight failed for "
            f"task_id={task.get('task_id')} patient_id={task.get('patient_id')}: "
            f"available={temporal_available} item_count={temporal_item_count} "
            f"error={temporal_error or '<none>'}"
        )

    LOGGER.info(
        "Temporal preflight passed for task_id=%s temporal_items=%.0f",
        task.get("task_id"),
        temporal_item_count,
    )


def main() -> int:
    """Run Exp 4 for one context arm."""

    args = parse_args()
    configure_logging(args.verbose)
    load_selected_env_keys(
        ".env",
        {"STDB_BINDINGS_MODULE", "STDB_URI", "STDB_MODULE_NAME", "STDB_TOKEN"},
    )
    load_env_file(args.env_file)
    client = OpenCodeGoClient.from_env(
        env_file=args.env_file,
        model=args.model,
        reasoning_effort=args.reasoning_effort,
    )
    tasks = load_tasks(Path(args.tasks_file))
    if args.task_limit is not None:
        tasks = tasks[: args.task_limit]

    retrieval_conn = None
    temporal_bridge = None
    if args.context_arm in SUPPORTED_RETRIEVAL_ARMS:
        retrieval_conn = build_neo4j_connection()
        if "temporal" in args.context_arm:
            from agentic_memory.temporal.bridge import TemporalBridge

            temporal_bridge = TemporalBridge()
            if tasks and not args.skip_temporal_preflight:
                assert_temporal_preflight(
                    conn=retrieval_conn,
                    bridge=temporal_bridge,
                    task=tasks[0],
                    arm=args.context_arm,
                    project_id=args.project_id,
                    graph_limit=args.graph_limit,
                    vector_top_k=args.vector_top_k,
                    vector_min_score=args.vector_min_score,
                    temporal_max_edges=args.temporal_max_edges,
                    temporal_half_life_hours=args.temporal_half_life_hours,
                    rerank_candidate_limit=args.rerank_candidate_limit,
                    rerank_return_limit=args.rerank_return_limit,
                )

    results: list[dict[str, Any]] = []
    try:
        for index, task in enumerate(tasks, start=1):
            LOGGER.info("Running Exp 4 task %s/%s id=%s", index, len(tasks), task.get("task_id"))
            retrieval_metrics: dict[str, Any] = {}
            if args.context_arm in FIXED_CONTEXT_ARMS:
                chart_packet = task[args.context_arm]
            else:
                if retrieval_conn is None:
                    raise RuntimeError("Retrieval context arm requested without Neo4j connection.")
                retrieval = build_exp3_retrieval_context(
                    conn=retrieval_conn,
                    task=task,
                    arm=args.context_arm,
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
                chart_packet = retrieval.context
                retrieval_metrics = retrieval.metrics

            result = run_task(
                client=client,
                task=task,
                context_arm=args.context_arm,
                chart_packet=chart_packet,
                retrieval_metrics=retrieval_metrics,
                temperature=args.temperature,
                max_tokens=args.max_tokens,
            )
            results.append(result)
            LOGGER.info(
                "Completed task id=%s parse_ok=%s latency_ms=%s total_tokens=%s retrieved_items=%s",
                task.get("task_id"),
                result["result"]["parse_ok"],
                result["result"]["latency_ms"],
                result["result"]["usage"]["total_tokens"],
                result.get("retrieval_metrics", {}).get("retrieved_item_count", ""),
            )
    finally:
        if retrieval_conn is not None:
            retrieval_conn.close()
        if temporal_bridge is not None:
            temporal_bridge.close()

    payload = {
        "experiment": "exp4_diagnostic_suggestion",
        "task_set": Path(args.tasks_file).name,
        "requested_model": args.model,
        "reasoning_effort": args.reasoning_effort,
        "context_arm": args.context_arm,
        "project_id": args.project_id,
        "n_tasks": len(results),
        "results": results,
    }
    output_path = write_artifact(Path(args.output_dir), payload)
    LOGGER.warning("Exp 4 results written to %s", output_path)
    print(output_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
