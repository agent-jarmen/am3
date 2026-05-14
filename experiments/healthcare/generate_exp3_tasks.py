"""Generate the first real Exp 3 healthcare task set and answer keys.

This script gives Exp 3 the same reproducible task-generation entrypoint that
Exp 2 already has. It mines deterministic pre-visit chart-prep tasks from the
corrected Synthea export and writes a canonical task JSON file that includes
both the chart snapshot and the future-window answer key.
"""

from __future__ import annotations

import argparse
import json
import logging
from collections import Counter
from pathlib import Path
import sys

_REPO_ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(_REPO_ROOT))

from experiments.healthcare.qa_generator import SyntheaQAGenerator


LOGGER = logging.getLogger("generate_exp3_tasks")


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments for deterministic Exp 3 task generation."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data-dir",
        type=Path,
        required=True,
        help="Path to the corrected Synthea export or embedded-export directory.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        required=True,
        help="Canonical task JSON path to write.",
    )
    parser.add_argument("--max-tasks", type=int, default=50)
    parser.add_argument("--future-window-days", type=int, default=30)
    parser.add_argument("--history-window-days", type=int, default=365)
    parser.add_argument("--min-future-signals", type=int, default=2)
    parser.add_argument("--min-prior-items", type=int, default=4)
    parser.add_argument("--max-tasks-per-patient", type=int, default=1)
    parser.add_argument("--seed", type=int, default=42)
    return parser.parse_args()


def build_summary(tasks: list[dict]) -> dict[str, object]:
    """Return a compact operator summary for the generated Exp 3 task bank."""
    return {
        "task_count": len(tasks),
        "category_counts": Counter(task.get("category") for task in tasks),
        "sample_labels": [task["label"] for task in tasks[:20]],
        "mean_future_signal_count": (
            round(
                sum(task["ground_truth"]["future_signal_count"] for task in tasks) / len(tasks),
                2,
            )
            if tasks
            else 0
        ),
    }


def main() -> int:
    """Generate Exp 3 tasks and deterministic future-window answer keys."""
    args = parse_args()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
    )

    LOGGER.info("Loading corrected healthcare export from %s", args.data_dir)
    generator = SyntheaQAGenerator(args.data_dir)
    tasks = generator.generate_previsit_focus_qa(
        max_tasks=args.max_tasks,
        future_window_days=args.future_window_days,
        history_window_days=args.history_window_days,
        min_future_signals=args.min_future_signals,
        min_prior_items=args.min_prior_items,
        max_tasks_per_patient=args.max_tasks_per_patient,
        seed=args.seed,
    )

    args.output.parent.mkdir(parents=True, exist_ok=True)
    generator.save_tasks(tasks, args.output)

    summary = build_summary(tasks)
    LOGGER.info("Wrote %s tasks to %s", summary["task_count"], args.output)
    print(json.dumps(summary, indent=2, default=lambda value: dict(value)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
