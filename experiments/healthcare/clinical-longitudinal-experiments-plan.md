# Clinical Longitudinal Experiments Plan

This document turns the earlier high-level idea into an implementation-ready
plan. The goal is to preserve the current baseline suite:

- `Exp 1`: temporal decay / active-medication baseline
- `Exp 2`: structured multi-hop graph baseline

and then add two new longitudinal experiments that are closer to real clinical
workflow:

- `Exp 3`: pre-visit clinical focus / chart-prep
- `Exp 4`: time-sliced diagnostic suggestion
- `Exp 5`: guideline-grounded follow-up / critical findings retrieval

Why this document exists:

- the baseline experiments prove the graph and temporal stack works
- the new experiments should test clinically meaningful reasoning without
  throwing away the baseline comparability we have already earned

## 1. Goal

Add two new experiment families that use the longitudinal patient record more
realistically than provider-attribution queries:

- `Exp 3 — Pre-Visit Clinical Focus`
- `Exp 4 — Time-Sliced Diagnostic Suggestion`
- `Exp 5 — Guideline-Grounded Follow-Up / Critical Findings`

These should remain separate from the current baseline suite so we can report:

1. structured retrieval gains (`Exp 1` / `Exp 2`)
2. clinically meaningful synthesis gains (`Exp 3` / `Exp 4`)

## 1.1 Evaluation Matrix

Use the experiment suite in two layers so we do not over-claim what the early
benchmarks prove.

| Experiment | Primary question | System under test | Uses answer-model synthesis? | Main metrics | Claim supported |
| --- | --- | --- | --- | --- | --- |
| `Exp 1` | Does temporal weighting improve retrieval rank for the right clinical fact? | retrieval layer only | no | `MRR`, `Hits@1`, `Hits@3`, latency | temporal retrieval quality |
| `Exp 2` | Does graph / structured retrieval beat vector-only on multi-hop cohort queries? | retrieval layer only | no | `Precision`, `Recall`, `F1`, latency | graph retrieval quality |
| `Exp 3` | Does the memory system help pre-visit chart preparation? | retrieval + fixed answer model | yes | focus score, grounded evidence rate, hallucination rate, latency, token usage | clinically useful synthesis |
| `Exp 4` | Does the memory system help time-sliced diagnostic reasoning? | retrieval + fixed answer model | yes | diagnosis match, evidence recall, hallucination rate, latency, token usage | clinically useful reasoning |
| `Exp 5` | Can the system identify patients needing follow-up using authoritative guidance plus chart-grounded evidence traces? | retrieval + fixed answer model + citation/trace layer | yes | patient-set `Precision`, `Recall`, `F1`, citation validity, grounded trace completeness, latency, token usage | clinically grounded follow-up / decision-support quality |

Interpretation rule:

- `Exp 1` and `Exp 2` are component benchmarks.
- `Exp 3`, `Exp 4`, and `Exp 5` are end-to-end benchmarks.
- We should not claim end-to-end clinical usefulness from `Exp 1` / `Exp 2`
  alone.
- We should not skip `Exp 1` / `Exp 2`, because they isolate where retrieval
  wins and losses come from.

## 2. Design Principles

- Use only chart state that would have existed at the task time.
- Keep ground truth deterministic and derivable from the dataset.
- Reward grounded synthesis, not generic medical boilerplate.
- Prefer automatic scoring first; reserve human review for borderline cases.
- Avoid requiring free-text notes, since Synthea does not provide them.

## 2.1 Operational Metrics We Should Track

Accuracy is not enough for a memory system benchmark. For every experiment
variant we should also track the operational metrics that affect real use.

Required metrics across the suite:

- `latency_ms`
  - total wall-clock time per task
- `retrieval_latency_ms`
  - time spent in the retrieval layer only
- `generation_latency_ms`
  - time spent in answer generation for synthesis experiments
- `input_tokens`
  - prompt / request tokens sent to the answer model
- `output_tokens`
  - completion tokens produced by the answer model
- `total_tokens`
  - total model tokens
- `retrieved_items_count`
  - number of nodes / edges / facts returned before answer synthesis
- `context_bytes` or `context_chars`
  - size of the provided context packet
- `estimated_cost_usd`
  - when provider pricing is stable enough to compute safely

Recommended derived metrics:

- `accuracy_per_second`
- `accuracy_per_1k_tokens`
- `accuracy_per_dollar`

Current state:

- `Exp 1` and `Exp 2` already record retrieval latency.
- `Exp 3` and `Exp 4` should record both retrieval and generation cost/latency
  from the start.
- If we later add a synthesis layer on top of `Exp 1` / `Exp 2`, those runs
  should also capture token and generation metrics separately from retrieval.

## 3. Shared Data Contract

Both new experiments need a reusable time-sliced patient-chart snapshot.

### 3.1 Snapshot Inputs

For a target patient and target encounter date, build a chart snapshot from all
records with dates `<= snapshot_date`.

Chart sections to include:

- active and historical conditions
- active medications
- recent observations
- recent procedures
- recent encounters

Recommended context windows:

- all conditions up to `snapshot_date`
- active medications at `snapshot_date`
- observations in the prior `365` days
- procedures in the prior `365` days
- encounters in the prior `365` days

### 3.2 Snapshot Outputs

Every generated task should contain:

- `patient_id`
- `snapshot_date`
- `target_encounter_id` when applicable
- `chart_snapshot`
  - structured lists, not just a single prompt string
- `future_window`
  - the post-snapshot interval used to derive the answer key

This allows us to evaluate both:

- retrieval quality
- synthesis quality

## 4. Exp 3 — Pre-Visit Clinical Focus

### 4.1 Clinical Intent

Simulate chart review before an upcoming visit. Ask the model what should be
reviewed or prioritized for that visit.

This is a better fit for longitudinal records than provider-attribution queries
because it resembles real pre-visit planning and chart preparation.

### 4.2 Task Generation Rule

Pick a target encounter and freeze the chart at the start of that encounter.

Recommended task selection rules:

- choose encounters with at least one meaningful downstream signal in the next
  `30` days:
  - new diagnosis
  - new medication
  - notable observation
  - procedure
- prefer encounters with enough prior chart history to make preparation
  meaningful
- skip trivial encounters that have no prior history and no follow-up signal

### 4.3 Prompt Shape

Candidate question template:

- `You are preparing for this patient's upcoming visit on {snapshot_date}. Based only on the chart so far, what should the clinician focus on, and what key issues, follow-up questions, or risks should be prioritized?`

Expected answer structure:

- top concerns / priorities
- supporting evidence from the prior chart
- follow-up questions
- possible tests / review items

### 4.4 Ground Truth

Ground truth is not a single sentence. It should be a structured answer key
derived from the post-visit chart window.

Recommended answer-key fields:

- `future_diagnoses`
  - diagnoses recorded within `30` days after the target encounter
- `future_medications_started`
  - medications with `START` in the same future window
- `future_observations`
  - clinically relevant observations in the future window
- `future_procedures`
  - procedures in the future window
- `preexisting_relevant_history`
  - prior conditions / meds / observations likely relevant to the visit

### 4.5 Scoring Plan

We want to score whether the model focused on the right things, not whether it
used the exact wording of the future chart.

Automatic metrics:

- `future_issue_recall`
  - fraction of future diagnoses / meds / procedures mentioned
- `history_relevance_recall`
  - fraction of known preexisting relevant chart items mentioned
- `grounded_evidence_rate`
  - fraction of claimed supporting facts that appear in the snapshot
- `hallucination_rate`
  - fraction of asserted facts unsupported by the snapshot or future window

Composite score:

- `exp3_focus_score`
  - weighted combination of:
    - future issue recall
    - grounded evidence rate
    - hallucination penalty

Optional human review subset:

- clinician-style rubric on:
  - usefulness
  - prioritization quality
  - safety / obvious omissions

## 5. Exp 4 — Time-Sliced Diagnostic Suggestion

### 5.1 Clinical Intent

Freeze the chart before or at the first complaint encounter tied to a new
condition, then ask the model for the most likely diagnosis and a short
differential.

This tests whether the system can use time-sliced longitudinal context to form
a reasonable diagnosis suggestion before the later chart resolves it.

### 5.2 Task Generation Rule

Choose a target condition event that appears to be the first onset of a new
diagnosis family for a patient.

Recommended selection rules:

- the diagnosis should be the first occurrence of that condition for the
  patient
- there should be at least one nearby encounter to anchor the complaint window
- there should be enough prior chart context to make the task non-trivial
- avoid conditions that are too vague or too chronically omnipresent to define
  a clear “first complaint” moment

### 5.3 Snapshot Boundary

Two useful variants:

- `visit-day variant`
  - include records up to and including the complaint encounter date
- `pre-visit variant`
  - include records strictly before the complaint encounter

Recommendation:

- start with the `visit-day variant`
- it is easier to ground in the available structured data

### 5.4 Prompt Shape

Candidate question template:

- `Based on the patient's chart up to this visit, what is the most likely diagnosis for the new clinical problem? Provide the top diagnosis, 2-3 reasonable alternatives, and the key evidence supporting each.`

Expected answer structure:

- top diagnosis
- short differential
- supporting evidence
- suggested next tests / questions

### 5.5 Ground Truth

Use future chart events in a defined window after the target encounter, such as
`30` or `60` days.

Recommended answer-key fields:

- `eventual_primary_diagnosis`
- `eventual_related_diagnoses`
- `confirming_observations`
- `followup_medications_started`
- `followup_procedures`

### 5.6 Scoring Plan

Automatic metrics:

- `top1_diagnosis_match`
  - exact or normalized concept match against eventual primary diagnosis
- `topk_diagnosis_overlap`
  - whether any listed differential overlaps eventual diagnosis set
- `supporting_evidence_recall`
  - whether cited facts are present in the snapshot and relevant
- `future_alignment`
  - whether recommended next steps align with what actually happened next
- `hallucination_rate`
  - unsupported claimed evidence or diagnoses

Composite score:

- `exp4_diagnostic_score`
  - weighted combination of:
    - top1 match
    - top-k overlap
    - supporting evidence recall
    - hallucination penalty

Important framing note:

- this should be described as `diagnostic suggestion` or `diagnostic reasoning`
  rather than definitive diagnosis
- Synthea is structured synthetic data, not a rich note-based diagnostic corpus

## 6. Retrieval / Input Assembly

The experiments should separate retrieval from answer synthesis so we can tell
whether failures came from poor context retrieval or poor reasoning on good
context.

### 6.1 Retrieval Variants

Recommended retrieval setups:

- `vector_only`
- `graph_only`
- `temporal_graph`
- optionally `full_hybrid`

### 6.2 Context Packet

All retrieval methods should produce the same normalized context packet:

- demographics if present
- conditions
- active medications
- recent observations
- recent procedures
- recent encounters

This packet is what the answer model sees.

### 6.3 Model Under Test

The answer-generation model should be fixed across retrieval variants so the
comparison remains about context quality, not model choice.

## 7. Task Schemas

### 7.1 Exp 3 Task Schema

```json
{
  "id": "EXP3-V0001",
  "patient_id": "uuid",
  "category": "previsit_focus",
  "snapshot_date": "2016-08-15",
  "target_encounter_id": "uuid",
  "query": "You are preparing for this patient's upcoming visit...",
  "chart_snapshot": {
    "conditions": [],
    "active_medications": [],
    "recent_observations": [],
    "recent_procedures": [],
    "recent_encounters": []
  },
  "answer_key": {
    "future_diagnoses": [],
    "future_medications_started": [],
    "future_observations": [],
    "future_procedures": [],
    "preexisting_relevant_history": []
  }
}
```

### 7.2 Exp 4 Task Schema

```json
{
  "id": "EXP4-D0001",
  "patient_id": "uuid",
  "category": "diagnostic_suggestion",
  "snapshot_date": "2014-03-10",
  "target_encounter_id": "uuid",
  "query": "Based on the patient's chart up to this visit, what is the most likely diagnosis...",
  "chart_snapshot": {
    "conditions": [],
    "active_medications": [],
    "recent_observations": [],
    "recent_procedures": [],
    "recent_encounters": []
  },
  "answer_key": {
    "eventual_primary_diagnosis": "string",
    "eventual_related_diagnoses": [],
    "confirming_observations": [],
    "followup_medications_started": [],
    "followup_procedures": []
  }
}
```

## 7.3 Exp 5 — Guideline-Grounded Follow-Up / Critical Findings

`Exp 5` is the planned clinical follow-up benchmark that sits beyond the
current retrieval baselines and beyond the first two longitudinal synthesis
experiments. The idea is to use an authoritative medical source to define what
should count as a follow-up-worthy or clinically important finding, then score
the system on whether it can identify the right patients and justify that
decision with both citations and chart-grounded evidence.

Before we treat that as novel, review the baseline EHR workflow note at
`D:\code\agentic-memory\docs\research\healthcare-experiments\ehr-baseline-workflows.md`.
The main risk is accidentally benchmarking commodity reminders, quality
dashboards, or drug alerts that modern EHRs already provide.

For the current authority-source strategy, also review
`D:\code\agentic-memory\docs\research\healthcare-experiments\EXP5_AUTHORITY_SOURCE_STACK.md`.
The current split is intentional:

- keep `Exp 2` closer to computable `CMS eCQMs` / `eCQI` measure-style tasks
- keep `Exp 5` closer to citable primary-care and guideline sources such as
  `NICE`, `USPSTF`, and targeted specialty guidance, with `PubMed` / `PMC`
  used as the evidence backstop rather than the primary rule source

The benchmark should not use a vague prompt like "find critical findings" with
no external anchor. Instead, the care rule should come from a source such as a
primary-care reference, handbook, or other medically authoritative guidance.
The patient graph should then be used to determine which patients match the
rule and which chart facts support that match.

The target output for each answer should contain three things:

- a patient set
- one or more guideline citations
- a chart-grounded decision trace showing the nodes, entities, dates, and
  relationships used from the patient record

The current preferred grounding architecture is a lightweight authority index,
not a giant scraped clinical corpus. That authority layer should store rule
metadata such as source, rule identifier, target population, trigger criteria,
exclusions, recommended action, evidence strength, and canonical citation URL.
At runtime, the system should match chart evidence to those rule nodes and emit
recommendations with both authority citations and chart-grounded traces.

That gives us two layers of evaluation at once:

- retrieval quality
  - did the system identify the right patients who need follow-up?
- reasoning transparency
  - did it tie the recommendation to both authority-grounded guidance and the
    actual chart evidence used?

Good rule families for `Exp 5` should require real multi-hop longitudinal
reasoning, for example:

- diabetes plus persistently abnormal glucose-related observations
- coronary disease plus missing expected statin therapy
- asthma plus repeated rescue-medication or respiratory encounter patterns
- medication-monitoring rules requiring both exposure and missing follow-up

The most compelling product-style evaluation for this family is not only a
single-patient benchmark. We should also plan a clinician-schedule workflow
where the system is given a full day of primary-care patients and asked to prep
visits, identify gaps, suggest workups, recommend follow-up scheduling, and
prioritize what matters most today while grounding every recommendation to both
authority citations and chart evidence.

The comparison setup should keep the answer model fixed and vary only the
retrieval / memory layer, such as:

- standard vector / vanilla RAG
- graph-only retrieval
- graph + temporal retrieval
- later hybrid + rerank variants

Primary metrics should include:

- patient-set `Precision`
- patient-set `Recall`
- patient-set `F1`
- citation validity
- grounded trace completeness
- unsupported-claim rate

This experiment is intentionally documented now but deferred until after the
current baseline suite and the first two longitudinal synthesis experiments are
in place.

## 8. Implementation Plan

### 8.1 Generator Changes

Extend:

- `D:\code\agentic-memory\experiments\healthcare\qa_generator.py`

Add:

- `generate_previsit_focus_qa(...)`
- `generate_diagnostic_suggestion_qa(...)`
- reusable helper to build time-sliced chart snapshots from the embedded export

### 8.2 New Experiment Scripts

Add:

- `D:\code\agentic-memory\experiments\healthcare\exp3_previsit_focus.py`
- `D:\code\agentic-memory\experiments\healthcare\exp4_diagnostic_suggestion.py`
- `D:\code\agentic-memory\experiments\healthcare\exp5_guideline_followup.py`

### 8.3 Shared Evaluation Helpers

Likely extend:

- `D:\code\agentic-memory\experiments\healthcare\eval_runner.py`

Add:

- answer normalization helpers
- overlap scoring helpers
- hallucination / grounding checks
- aggregate metrics for `exp3` and `exp4`

### 8.4 Output Artifacts

Add task files:

- `experiments/healthcare/tasks/exp3_tasks_*.json`
- `experiments/healthcare/tasks/exp4_tasks_*.json`
- `experiments/healthcare/tasks/exp5_tasks_*.json`

Add result files:

- `experiments/healthcare/results/exp3_*.json`
- `experiments/healthcare/results/exp4_*.json`
- `experiments/healthcare/results/exp5_*.json`

## 9. Suggested Execution Order

1. Run the current corrected baseline:
   - `Exp 1`
   - `Exp 2`
2. Implement `Exp 3` task generation first.
3. Implement `Exp 3` scoring and run a small smoke subset.
4. Implement `Exp 4` task generation next.
5. Implement `Exp 4` scoring and run a small smoke subset.
6. Only then fold `Exp 3` and `Exp 4` into the larger healthcare experiment
   report.

## 10. Open Questions

- What future window is best for `Exp 3` and `Exp 4`:
  - `30` days
  - `60` days
  - condition-specific windows
- Should `Exp 4` require exact diagnosis-name match, or concept-family match?
- Should we add a small human-review rubric for a subset of `Exp 3` outputs?
- Should `Exp 3` and `Exp 4` be retrieval-only first, or end-to-end
  retrieval-plus-synthesis from the start?

Current recommendation:

- use `30` day windows first
- allow normalized concept-family matching where exact wording differs
- start with automatic scoring, then optionally audit a small human-reviewed
  subset
