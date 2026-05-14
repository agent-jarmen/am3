# Healthcare Experiments

This directory contains the healthcare benchmark and experiment work built on
the corrected `synthea-scale-mid-fhirfix` dataset.

Why this README exists:

- the runnable code currently lives in a few shared files at the top of
  `experiments/healthcare`
- the benchmark suite is growing
- each experiment now has its own documentation home so future agents and
  humans can find the right code, task files, and interpretation notes without
  re-reading the whole planning history

## Canonical Host

The canonical VM details for the corrected healthcare benchmark state live in:

- `G:\My Drive\kubuntu\Tangent\agentic-memory-private\healthcare-experiment-host.md`

Operationally, the live experiment/dashboard path is:

- Hetzner checkout: `/root/agentic-memory`
- dashboard Postgres: Hetzner-local `127.0.0.1:5432`
- dashboard service: served from Hetzner, normally behind Cloudflare Access

Do not use `m26-vm` for the healthcare benchmark workflow. Local Windows
checkouts are for code review, editing, backup, and source control sync; they
are not the canonical place to execute experiments, score result JSON, load
dashboard data, or serve the dashboard.

## Experiment Index

### Exp 1 — Temporal Decay

Documentation home:

- `D:\code\agentic-memory\experiments\healthcare\exp1_temporal_decay\README.md`
- `D:\code\agentic-memory\experiments\healthcare\exp1_temporal_decay\DESIGN.md`

Primary code:

- `D:\code\agentic-memory\experiments\healthcare\exp1_temporal_decay.py`

### Exp 2 — Multi-hop Graph vs Vector

Documentation home:

- `D:\code\agentic-memory\experiments\healthcare\exp2_multihop\README.md`
- `D:\code\agentic-memory\experiments\healthcare\exp2_multihop\DESIGN.md`
- `D:\code\agentic-memory\experiments\healthcare\exp2_multihop\RESULTS_2026-04-21.md`

Primary code:

- `D:\code\agentic-memory\experiments\healthcare\exp2_multihop.py`

### Exp 3 — Pre-Visit Clinical Focus

Documentation home:

- `D:\code\agentic-memory\experiments\healthcare\exp3_previsit_focus\README.md`
- `D:\code\agentic-memory\experiments\healthcare\exp3_previsit_focus\PLAN.md`
- `D:\code\agentic-memory\experiments\healthcare\exp3_previsit_focus\OPENCODEGO_EXECUTION.md`

## Shared Support Files

These files are shared by multiple healthcare experiments:

- `D:\code\agentic-memory\experiments\healthcare\qa_generator.py`
  - deterministic benchmark task / answer-key generation from the corrected
    dataset
- `D:\code\agentic-memory\experiments\healthcare\eval_runner.py`
  - scoring, aggregate metrics, and result JSON writing
- `D:\code\agentic-memory\experiments\healthcare\generate_exp2_tasks.py`
  - reproducible Exp 2 task-generation entrypoint
- `D:\code\agentic-memory\experiments\healthcare\generate_exp3_tasks.py`
  - reproducible Exp 3 task-generation entrypoint

Generated task/result JSON belongs on the healthcare VM, not in the local
working tree. Keep the repo focused on code, schemas, runner logic, and docs;
use VM-local paths for large generated fixtures and run outputs.

Task fixtures committed in this checkout as of the 2026-05-07 documentation
audit:

- `D:\code\agentic-memory\experiments\healthcare\tasks\exp1A_tasks_supersession_mid_fhirfix.json`
- `D:\code\agentic-memory\experiments\healthcare\tasks\exp1A_tasks_regimen_change_mid_fhirfix.json`
- `D:\code\agentic-memory\experiments\healthcare\tasks\exp1A_tasks_recurring_condition_mid_fhirfix.json`
- `D:\code\agentic-memory\experiments\healthcare\tasks\exp1A_tasks_dose_escalation_mid_fhirfix.json`
- `D:\code\agentic-memory\experiments\healthcare\tasks\exp1A_tasks_summary_mid_fhirfix.json`
- `D:\code\agentic-memory\experiments\healthcare\tasks\exp1B_counterfactual_timing_mid_fhirfix.json`
- `D:\code\agentic-memory\experiments\healthcare\tasks\exp4_diagnostic_suggestion_mixed_v1.json`

Older or generated fixture names such as `exp1_tasks_mid_fhirfix.json`,
`exp2_tasks_mid_fhirfix.json`, and `exp3_tasks_mid_fhirfix*.json` may appear in
historical notes or VM-local run artifacts, but they are not present in this
checkout right now.

## Dashboard Experiment Info

The private experiments dashboard has an editable write-up source:

- `D:\code\agentic-memory\experiments\healthcare\dashboard\INFO.md`

The dashboard renders that file on its `Info` page as read-only content. If
important experiment details change, update `INFO.md` in the same commit or
follow-up commit. Examples that should update `INFO.md`:

- experiment purpose, design, or method changes
- new or retired experiment arms
- new task families or changed answer-key logic
- major result interpretation changes
- planned experiments moving from roadmap to implementation
- caveats that affect how dashboard readers should interpret results

Collaborator comments in the dashboard are intentionally separate from
`INFO.md`; they are VM-local notes for ideas and review, not the canonical
write-up.

## Planning / Context Docs

- `D:\code\agentic-memory\experiments\healthcare\synthea-experiments-scale.md`
  - scale plan, infra notes, corrected baseline, host notes
- `D:\code\agentic-memory\experiments\healthcare\clinical-longitudinal-experiments-plan.md`
  - planned later-stage clinical synthesis experiments
- `D:\code\agentic-memory\experiments\healthcare\experimental-synopsis.md`
  - short experiment framing summary
- `D:\code\agentic-memory\experiments\healthcare\dashboard\README.md`
  - Hetzner-local Postgres refresh path, result normalization, and dashboard
    projection notes

## Benchmark Framing

- `Exp 1` and `Exp 2` are currently best treated as internal ablation /
  tuning benchmarks.
- They are useful for measuring parts of the retrieval stack, but they are not
  yet the full “our whole system vs alternatives” story.
- Future clinically richer experiments should build on this baseline layer,
  not replace it.
