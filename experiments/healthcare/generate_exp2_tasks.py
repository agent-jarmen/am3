"""Generate the canonical Exp 2 healthcare task set and answer keys.

This script exists so Exp 2 task generation is reproducible from the repo
instead of depending on an ad hoc remote shell snippet. It loads the corrected
Synthea export, builds the richer multihop benchmark tasks through
``SyntheaQAGenerator.generate_cohort_qa(...)``, writes the canonical task JSON,
and prints a compact summary that operators can use to verify the result.

Exp 2 is intentionally deterministic. The "answers" are not model-generated;
they are derived directly from the structured dataset and embedded into the
output task JSON as ground-truth patient/provider id lists for scoring.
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


LOGGER = logging.getLogger("generate_exp2_tasks")


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments for canonical Exp 2 generation."""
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
    parser.add_argument("--min-patient-overlap", type=int, default=20)
    parser.add_argument("--min-provider-count", type=int, default=5)
    parser.add_argument("--min-lift", type=float, default=1.0)
    parser.add_argument(
        "--max-condition-medication-pairs",
        type=int,
        default=60,
        help="Maximum number of condition+medication pair templates to keep.",
    )
    parser.add_argument(
        "--max-condition-observation-pairs",
        type=int,
        default=60,
        help="Maximum number of condition+observation pair templates to keep.",
    )
    parser.add_argument("--max-pairs-per-condition", type=int, default=8)
    parser.add_argument("--max-pairs-per-medication", type=int, default=6)
    parser.add_argument("--max-pairs-per-observation", type=int, default=8)
    return parser.parse_args()


def build_summary(tasks: list[dict]) -> dict:
    """Return a compact summary for operator verification and dashboard prep."""
    return {
        "task_count": len(tasks),
        "category_counts": Counter(task.get("category") for task in tasks),
        "task_family_counts": Counter(
            task.get("task_family", "condition_medication") for task in tasks
        ),
        "sample_labels": [task["label"] for task in tasks[:20]],
    }


def main() -> int:
    """Generate Exp 2 tasks and deterministic answer keys."""
    args = parse_args()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
    )

    LOGGER.info("Loading corrected healthcare export from %s", args.data_dir)
    generator = SyntheaQAGenerator(args.data_dir)
    tasks = generator.generate_cohort_qa(
        min_patient_overlap=args.min_patient_overlap,
        min_provider_count=args.min_provider_count,
        min_lift=args.min_lift,
        max_pairs=args.max_condition_medication_pairs,
        max_condition_observation_pairs=args.max_condition_observation_pairs,
        max_pairs_per_condition=args.max_pairs_per_condition,
        max_pairs_per_medication=args.max_pairs_per_medication,
        max_pairs_per_observation=args.max_pairs_per_observation,
    )

    args.output.parent.mkdir(parents=True, exist_ok=True)
    generator.save_tasks(tasks, args.output)

    summary = build_summary(tasks)
    LOGGER.info("Wrote %s tasks to %s", summary["task_count"], args.output)
    print(json.dumps(summary, indent=2, default=lambda value: dict(value)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
