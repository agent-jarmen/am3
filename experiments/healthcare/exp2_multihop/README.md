# Exp 2 — Rebuilt Multi-hop Reasoning

This is the documentation home for the rebuilt Experiment 2 benchmark.

What it measures:

- whether explicit graph traversal beats a vector-only baseline on multihop
  healthcare reasoning tasks mined from real dataset overlaps

Current task families:

- patient cohort
  - `Which patients have condition X and are prescribed medication Y?`
- provider attribution
  - `Which providers treated patients who have condition X and are prescribed medication Y?`

Why this version replaced the old one:

- the earlier benchmark only had a few hand-picked provider tasks
- this version mines many more benchmarkable tasks from the corrected dataset
- it keeps deterministic scoring while giving Exp 2 broader coverage

## Code Involved

Primary entry point:

- `D:\code\agentic-memory\experiments\healthcare\exp2_multihop.py`

Shared scoring code:

- `D:\code\agentic-memory\experiments\healthcare\eval_runner.py`

Shared task generation:

- `D:\code\agentic-memory\experiments\healthcare\qa_generator.py`

Neo4j connection layer:

- `D:\code\agentic-memory\src\agentic_memory\core\connection.py`

## Canonical Task Fixture

The historical full Exp 2 task file referenced by prior result notes is:

- `D:\code\agentic-memory\experiments\healthcare\tasks\exp2_tasks_mid_fhirfix.json`

That file is not present in this checkout as of the 2026-05-07 documentation
audit. Treat it as generated/VM-local or historical unless it is regenerated
from the current code path.

Current generation entrypoint:

- `D:\code\agentic-memory\experiments\healthcare\generate_exp2_tasks.py`

The runner can also generate a temporary task file under the selected
`--output-dir` when no `--tasks-file` is provided; the current default name in
code is `exp2_tasks_generated.json`.

A regenerated full Exp 2 task file should contain:

- query text
- task category
- answer entity type
- mined condition / medication family
- deterministic ground-truth ids
- support counts for both patients and providers

## Current Comparison

Current retrieval methods:

- `cypher_multihop`
- `vector_only`

Current aggregate correctness metrics:

- `Precision`
- `Recall`
- `F1`

Current operational metrics:

- `latency_ms`
- `embedding_latency_ms`
- `graph_query_latency_ms`
- `query_prompt_tokens`
- `query_total_tokens`
- `query_embedding_cost_usd`

## Output Location

By default the script writes result JSON files under:

- `experiments/healthcare/results`

on the machine where it is run. For the live benchmark workflow, that machine
should be the Hetzner experiment host, not local Windows or `m26-vm`.

## Related Docs

- `D:\code\agentic-memory\experiments\healthcare\exp2_multihop\DESIGN.md`
- `D:\code\agentic-memory\experiments\healthcare\synthea-experiments-scale.md`
