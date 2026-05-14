# Exp 5: Guideline-Grounded Follow-Up / Critical Findings

Exp 5 is the planned clinical decision-support benchmark. It asks whether the
memory system can identify patients who need follow-up or prioritization by
combining chart evidence with an explicit authoritative rule.

This folder is only the scaffold. It intentionally does not lock final medical
rules yet; those should be reviewed when the clinical/research team is ready to
think actively.

## Benchmark Shape

The unit of evaluation is not just one patient answer. The preferred workflow is
a primary-care schedule or panel:

- input: a set of patients and a small authority-rule index
- task: find patients needing follow-up, reminders, workup, or prioritization
- output: patient set, cited rule, chart-grounded trace, recommended action
- comparison arms: vector-only, graph-only, graph+temporal, graph+vector+temporal,
  and later rerank variants

## Why This Is Different From EHR Alerts

Exp 5 should avoid measuring commodity EHR reminders by themselves. A strong
task should require longitudinal or multi-hop reasoning, evidence traceability,
or cross-record cleanup that ordinary interruptive alerts often do poorly.

Good examples:

- repeated abnormal observations plus missing follow-up
- condition plus medication exposure plus missing monitoring
- diagnosis family plus contraindicating/coexisting condition
- day-of-schedule triage across 25-30 patients with cited rationale

Weak examples:

- a single missing vaccine reminder
- a simple age-only screening reminder
- a drug-drug interaction alert already handled by commodity EHR/CDS systems

## Files

- `authority_sources.md`
  - source inventory and which rule families they can support
- `rule_schema.json`
  - proposed machine-readable rule-node shape
- `rule_seeds.json`
  - non-final seed rules to review and refine later

## Current Status

Ready for source/rule review, not ready for benchmark execution.

Next implementation files, after review:

- `build_authority_index.py`
- `generate_tasks.py`
- `run.py`
- `score_results.py`
