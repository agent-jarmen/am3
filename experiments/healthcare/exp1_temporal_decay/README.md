# Exp 1 — Temporal Decay

This is the documentation home for Experiment 1.

What it measures:

- whether the temporal retrieval stack ranks the correct clinical fact higher
  when temporal decay is enabled
- how different half-life settings change retrieval quality

Important framing:

- this is an **ablation benchmark**
- it is **not** a full-system benchmark against all alternatives
- it answers:
  - “does temporal decay help inside this temporal retrieval system?”

## Code Involved

Primary entry point:

- `D:\code\agentic-memory\experiments\healthcare\exp1_temporal_decay.py`

Shared scoring code:

- `D:\code\agentic-memory\experiments\healthcare\eval_runner.py`

Shared task generation:

- `D:\code\agentic-memory\experiments\healthcare\qa_generator.py`

Temporal bridge used by the experiment:

- `D:\code\agentic-memory\src\agentic_memory\temporal\bridge.py`

## Current Task Fixture

This older Exp 1 page predates the Exp 1A/1B split. The legacy aggregate task
file below is not present in this checkout as of the 2026-05-07 documentation
audit:

- `D:\code\agentic-memory\experiments\healthcare\tasks\exp1_tasks_mid_fhirfix.json`

Current committed Exp 1-family fixtures are:

- `D:\code\agentic-memory\experiments\healthcare\tasks\exp1A_tasks_supersession_mid_fhirfix.json`
- `D:\code\agentic-memory\experiments\healthcare\tasks\exp1A_tasks_regimen_change_mid_fhirfix.json`
- `D:\code\agentic-memory\experiments\healthcare\tasks\exp1A_tasks_recurring_condition_mid_fhirfix.json`
- `D:\code\agentic-memory\experiments\healthcare\tasks\exp1A_tasks_dose_escalation_mid_fhirfix.json`
- `D:\code\agentic-memory\experiments\healthcare\tasks\exp1A_tasks_summary_mid_fhirfix.json`
- `D:\code\agentic-memory\experiments\healthcare\tasks\exp1B_counterfactual_timing_mid_fhirfix.json`

The committed Exp 1-family fixtures contain:

- question text
- patient id
- category
- deterministic ground truth
- deterministic competing answers when applicable

## Current Metrics

Per-query correctness:

- `rr`
- `h1`
- `h3`

Aggregate correctness:

- `MRR`
- `Hits@1`
- `Hits@3`

Operational metrics:

- `latency_ms`
- `retrieved_edges_count`
- `candidate_count`
- `median_latency_ms`
- `p95_latency_ms`
- `max_latency_ms`

## Output Location

By default the script writes result JSON files under:

- `experiments/healthcare/results`

on the machine where it is run.

## Related Docs

- `D:\code\agentic-memory\experiments\healthcare\exp1_temporal_decay\DESIGN.md`
- `D:\code\agentic-memory\experiments\healthcare\synthea-experiments-scale.md`
