# Exp 3 — Pre-Visit Clinical Focus

This is the documentation home for `Exp 3`.

What it is:

- a clinician-style pre-visit chart-preparation benchmark
- built on time-sliced patient records
- intended to test whether the memory system helps prioritize what matters
  before a visit

Why `Exp 3` matters:

- `Exp 1` proved temporal retrieval behavior
- `Exp 2` proved structured graph retrieval behavior
- `Exp 3` is where the benchmark starts resembling a real clinical workflow

Core question:

- given only the chart state available before a target encounter, what should a
  clinician focus on, ask about, or prioritize for that visit?

Primary planning doc:

- `D:\code\agentic-memory\experiments\healthcare\clinical-longitudinal-experiments-plan.md`

Concrete implementation plan:

- `D:\code\agentic-memory\experiments\healthcare\exp3_previsit_focus\PLAN.md`

Expected future code entry points:

- `D:\code\agentic-memory\experiments\healthcare\exp3_previsit_focus.py`
- likely shared answer-synthesis support in a helper such as:
  - `D:\code\agentic-memory\experiments\healthcare\clinical_reasoning_runner.py`

Expected task / result locations:

- `D:\code\agentic-memory\experiments\healthcare\tasks\exp3_tasks_*.json`
- `D:\code\agentic-memory\experiments\healthcare\results\exp3_*.json`

Current design stance:

- `Exp 3` should be an end-to-end benchmark
- it should use one fixed answer model
- it should compare retrieval/context arms, not model vendors
- it should reward grounded pre-visit prioritization, not generic clinical
  boilerplate
