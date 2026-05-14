# Healthcare Experiment Readiness Snapshot

Date: 2026-04-24

This is a working handoff for the healthcare benchmark track. It focuses on
what can safely progress without designing a new judge or making clinical rule
decisions while the project owner is offline.

## Current Position

Exp 3 has enough results to compare context arms, but the current
`hallucination_rate` is only a lexical unsupported-evidence proxy. Do not use it
as a final hallucination claim. Before publishing or optimizing heavily against
Exp 3 scores, design a better judge/review process.

The safer overnight direction is groundwork for Exp 4 and Exp 5:

- Exp 4: mine Synthea/Neo4j for viable time-sliced diagnostic suggestion anchors.
- Exp 5: scaffold citable authority-rule infrastructure without locking final
  medical rules.

## Exp 3 Status

Ready:

- Fixed-context and retrieval-arm runner exists.
- `graph_only` full run completed.
- real `graph_temporal` full run completed with temporal bridge active.
- dashboard now presents focus, future recall, grounded evidence, unsupported
  evidence, token usage, and latency.

Not ready:

- final hallucination metric
- final claim language
- expensive additional arms, until scoring is less misleading

Recommended next decision:

- design scorer/judge v2 with clinician-review-compatible evidence labels:
  supported, weakly supported, contradicted, unsupported, not scorable.

## Exp 4 Status

Ready:

- Plan exists for time-sliced diagnostic suggestion.
- Candidate-mining scaffold exists:
  `experiments/healthcare/exp4_diagnostic_suggestion/mine_candidates.py`
- README exists:
  `experiments/healthcare/exp4_diagnostic_suggestion/README.md`
- Stratified candidate report exists:
  `experiments/healthcare/exp4_diagnostic_suggestion/generated/EXP4_CANDIDATE_MINING_REPORT.md`
- Runnable task-generation, model-run, and scoring entrypoints now exist:
  `experiments/healthcare/exp4_diagnostic_suggestion/generate_tasks.py`,
  `experiments/healthcare/exp4_diagnostic_suggestion/run.py`, and
  `experiments/healthcare/exp4_diagnostic_suggestion/score_results.py`
- First mixed-family task bank exists:
  `experiments/healthcare/tasks/exp4_diagnostic_suggestion_mixed_v1.json`

The miner scans first-onset condition events and requires:

- first occurrence for the patient
- enough prior chart context
- same-day anchor visit evidence
- follow-up rows inside the configured future window

Latest mining result:

- scanned 24,000 condition rows across eight offsets
- accepted 416 viable anchors
- preserved all 416 candidate records in JSON
- top-ranked examples include diabetic renal disease, cardiac arrest history,
  emphysema, colon polyps, stroke, osteoporosis, and lung/colon cancer families
- approved mixed-family v1 yields 48 runnable tasks across diabetic renal
  disease, COPD/emphysema, stroke, lung cancer, colon polyp/cancer, and
  pneumonia

Not ready:

- final clinical validation of the automatic Exp 4 scorer
- full Exp 4 run matrix beyond pilot results

Recommended next decision:

- inspect the 10-task pilot across `full_raw_chart_until_anchor`,
  `vector_only`, `graph_vector_temporal`, and `everything_rerank`; if parsing
  and score distributions look sane, run the full 48-task matrix.

## Exp 5 Status

Ready:

- Authority-rule scaffold exists:
  `experiments/healthcare/exp5_guideline_followup/`
- Source inventory exists:
  `experiments/healthcare/exp5_guideline_followup/authority_sources.md`
- Proposed rule schema exists:
  `experiments/healthcare/exp5_guideline_followup/rule_schema.json`
- Non-final seed rules exist:
  `experiments/healthcare/exp5_guideline_followup/rule_seeds.json`

Current source candidates:

- USPSTF recommendations
- NICE guidance
- ADA Standards of Care in Diabetes
- ACC/AHA chronic coronary disease guideline
- NHLBI asthma management guidance
- CDC adult immunization schedules

Not ready:

- final rule selection
- clinician review
- computable patient-set labels
- runtime authority index
- benchmark runner

Recommended next decision:

- pick 2-3 rule families that are not just commodity EHR reminders and are
  well represented in Synthea.

## Dashboard Status

Ready:

- dashboard is served from Hetzner
- refresh path is Hetzner-local
- dashboard query storage is Hetzner-local Postgres, not D1
- Exp 3 metric presentation is more intuitive
- stale raw rows are now removed during dashboard reload

Canonical refresh:

```bash
cd /root/agentic-memory
python3 experiments/healthcare/dashboard/refresh_dashboard.py
```

For a finished result JSON outside the canonical results directory, use the
publish wrapper on Hetzner:

```bash
cd /root/agentic-memory
python3 experiments/healthcare/dashboard/publish_result_bundle.py \
  --result-file experiments/healthcare/results/<completed_result>.json
```

Known documentation caveat:

- Some historical notes still name generated VM-local task files such as
  `exp2_tasks_mid_fhirfix.json` and `exp3_tasks_mid_fhirfix*.json`. Those files
  were not present in this checkout during the 2026-05-07 documentation audit;
  verify on Hetzner before treating them as current runnable fixtures.

## Do Not Do While Owner Is Offline

- Do not design the final hallucination judge alone.
- Do not publish Exp 3 hallucination claims.
- Do not convert Exp 5 seed rules into final medical rules without review.
- Do not run expensive model arms merely to produce more rows under a flawed
  metric.
