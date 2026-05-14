# Healthcare Experiments Dashboard Info

This file is the editable narrative layer for the private healthcare experiment dashboard.
The dashboard reads it from the repo so we can refine the experiment descriptions as the
benchmark design changes.

## How To Edit This Page

- Edit this file in the repo: `experiments/healthcare/dashboard/INFO.md`
- On the Hetzner experiment host, the live path is `/root/agentic-memory/experiments/healthcare/dashboard/INFO.md`
- Refresh the dashboard Info page after editing. The API reads this markdown at request time.
- Keep result data and generated JSON/CSV files out of this document. Link concepts and methods here; inspect run artifacts through the dashboard tables.

## Experiment 1: Temporal Decay Baseline

### Purpose

Exp 1 tested whether adding temporal decay to retrieval improved simple healthcare
questions where time should matter. The old version compared flat retrieval against
decay half-lives such as 24 hours and 168 hours on the `synthea-scale-mid-fhirfix`
corpus.

### Question Families

- Latest active condition: "Which condition is the latest still-active one for this patient?"
- Active medications on a date: "Which medications were active for this patient on this date?"

### Design

Each task asked for a patient-specific answer at an `as_of` date. The core comparison was:

- Flat retrieval with no temporal decay.
- Temporal decay retrieval with a short half-life.
- Temporal decay retrieval with a longer half-life.

### What We Learned

The old Exp 1 result was not a clean win for temporal decay. Decay mostly hurt by causing
a small set of tasks to collapse to empty answer lists, and the 24-hour and 168-hour runs
were identical across all tasks. That made the result look more like a setup/task-design
problem than a meaningful half-life tuning result.

### Status

Old Exp 1 should be treated as a diagnostic baseline, not the final temporal-retrieval
claim. The successor design is split into Exp 1A and Exp 1B.

## Experiment 1A: Temporal Retrieval Under Valid-Time Distractors

### Purpose

Exp 1A is the replacement experiment for the original temporal decay benchmark. It is
designed to test whether temporal retrieval helps when the graph contains realistic
same-family distractors outside the query's `as_of` time.

### Method

Tasks are generated so the gold fact should overlap `as_of`, while at least some tasks
also contain plausible distractors whose validity intervals are entirely before or after
`as_of`. This prevents decay from being a no-op and makes the temporal ranking problem
explicit.

### Task Families

- Supersession tasks: a newer valid clinical fact replaces an older one.
- Regimen-change tasks: medication or treatment context changes over time.
- Recurring-condition tasks: similar conditions recur across different intervals.
- Dose-escalation tasks: the same medication base appears with different strength or
  description strings across intervals.

### Dashboard Interpretation

Use Exp 1A to ask whether temporal retrieval improves ranking when old or future facts
are plausible but wrong for the query time. The key comparison should be arm-level ranking
quality and failure modes, not only average score.

## Experiment 1B: Counterfactual Timing

### Purpose

Exp 1B is the planned end-to-end clinical QA follow-up to Exp 1A. It keeps the useful
yes/no timing shape that did not fit Exp 1A's retrieval-only invariant, but expands the
scope to retrieval plus fixed LLM answer synthesis.

### Method

The task set should reuse Exp 1A-style temporal fixtures and add answer families such as
medication reconciliation, event-anchored medication lists, regimen timelines, date
deltas, first occurrence, and active problem lists. The key arms compare SQL, vector,
graph, hybrid, full graph+vector+temporal, and the same full stack with temporal behavior
ablated.

### Dashboard Interpretation

Use Exp 1B to inspect temporal boundary reasoning in generated answers. A good model
should distinguish "this happened for the patient" from "this was true at the requested
time," and should reduce anachronistic facts compared with non-temporal baselines.

### Status

Planned. Do not present Exp 1B as complete until the runner, judge calibration, task
fixtures, and preflight gates exist and pass.

## Experiment 2: Multi-Hop Clinical Retrieval

### Purpose

Exp 2 evaluates whether retrieval can support questions that require connecting multiple
clinical facts rather than retrieving a single direct edge or record.

### Method

The result artifacts in the dashboard represent multi-hop retrieval runs loaded into the
same normalized run tables as the other experiments. Depending on the task family, the
system may need to bridge conditions, medications, observations, procedures, encounters,
or timing constraints before ranking the final evidence.

### Dashboard Interpretation

Use Exp 2 to inspect run coverage and retrieval behavior across task groups. If answer
rows are not loaded for a run, start from the run table and source JSON artifacts before
interpreting model-answer metrics.

## Experiment 3: Pre-Visit Clinical Focus

### Purpose

Exp 3 evaluates whether different context-building arms help a model prepare a focused
primary-care style pre-visit summary. Instead of asking for one fact, the task asks the
model to identify clinically relevant future issues and supporting history using only
information available at the task snapshot date.

### Context Arms

- `curated_snapshot_oracle`: compact deterministic chart snapshot created by the task generator.
- `full_raw_chart_until_visit`: large raw chart snapshot up to the visit.
- `graph_only`: patient-scoped, time-sliced context from the healthcare Neo4j graph.
- `vector_only`: patient-scoped, time-sliced context ranked with Nemotron query embeddings.
- `vector_rerank`: vector context followed by the configured reranker.
- `graph_vector`: combined graph and vector context.
- `graph_temporal`: graph context plus temporal rows from SpacetimeDB when the temporal bridge is active.
- `graph_vector_temporal`: combined graph, vector, and temporal context.
- `everything_rerank`: graph, vector, temporal, and reranking together when all dependencies are configured.

### Method

Each task contains a patient id, snapshot date, fixed visit-prep prompt, and deterministic
future-window answer key. Fixed-context baselines read the context packet embedded in the
task file. Retrieval arms build a fresh patient-scoped, time-sliced context packet at run
time from Neo4j, vector embeddings, SpacetimeDB temporal rows, and optional reranking.

The answer model is held fixed across arms so the comparison is about context construction,
not model choice. The scorer compares the structured model answer against deterministic
future-window targets and chart-grounding fields. The dashboard loads one row per run and
one row per model answer.

### Metrics

- Exp 3 focus score: overall pre-visit relevance score.
- Future issue recall: whether important future clinical issues were recovered.
- History relevance recall: whether useful prior context was identified.
- Grounded evidence rate: how much of the answer is supported by chart evidence.
- Hallucination rate: unsupported or invented claims.
- Token, latency, and estimated cost fields: operational cost proxies.

### Dashboard Interpretation

Start at the experiment card, drill into an arm, then inspect run-level charts and answer
rows. Compare score with token and latency cost; the best arm is not necessarily the one
with the largest context packet.

Current interpretation caveat: temporal and rerank arms should only be interpreted as
true temporal/rerank runs when the run metadata and logs show the relevant dependency was
available. Earlier smoke artifacts may have used fallback behavior and should be treated as
validation artifacts rather than final arm results.

## Experiment 4: Time-Sliced Diagnostic Suggestion

### Purpose

Exp 4 is planned as the next longitudinal synthesis benchmark after Exp 3. It freezes the
chart at or before a first complaint encounter and asks the model for the most likely
diagnostic direction plus a short differential.

### Design

The task generator should identify a target condition that appears to be the first onset
of a diagnosis family for a patient. The snapshot boundary is the important experimental
control:

- Visit-day variant: include records up to and including the complaint encounter.
- Pre-visit variant: include records strictly before that encounter.

The recommended first implementation is the visit-day variant because it is easier to
ground in Synthea's structured data.

### Method

Each task should provide a normalized chart snapshot and ask for:

- top diagnosis
- 2-3 reasonable alternatives
- supporting evidence
- suggested next tests or questions

The answer key should be derived from future chart events in a defined follow-up window,
such as 30 or 60 days after the target encounter.

### Planned Metrics

- `top1_diagnosis_match`
- `topk_diagnosis_overlap`
- `supporting_evidence_recall`
- `future_alignment`
- `hallucination_rate`
- composite `exp4_diagnostic_score`

### Dashboard Interpretation

Once implemented, use Exp 4 to test whether memory improves diagnostic suggestion from a
time-sliced chart, not whether the model can make a definitive diagnosis. This should be
reported as diagnostic reasoning support, not clinical diagnosis.

### Status

Candidate mining scaffold exists and has produced a viable first report on Hetzner.
The current miner lives at
`experiments/healthcare/exp4_diagnostic_suggestion/mine_candidates.py` and writes:

- `experiments/healthcare/exp4_diagnostic_suggestion/generated/EXP4_CANDIDATE_MINING_REPORT.md`
- `experiments/healthcare/exp4_diagnostic_suggestion/generated/exp4_candidate_mining_report.json`

The current accepted candidates are only anchors for task construction. They are not
final Exp 4 QA tasks and should be reviewed before generating model prompts.

## Experiment 5: Guideline-Grounded Follow-Up / Critical Findings

### Purpose

Exp 5 is planned as the clinically richer follow-up benchmark. It asks whether the system
can identify patients needing follow-up or prioritization by combining chart evidence with
an authoritative guideline or rule source.

### Design

The benchmark should not be a vague "find critical findings" prompt. Each task family
should be anchored to an explicit authority source such as NICE, USPSTF, or a targeted
specialty guideline. PubMed or PMC can support citations and rationale, but should not be
the primary rule source.

### Method

The preferred architecture is a lightweight authority index, not a giant scraped clinical
corpus. Each rule node should store:

- authority source
- rule identifier
- target population
- trigger criteria
- exclusions
- recommended action
- evidence strength
- citation URL

At runtime, the system should match chart evidence to those rule nodes and output both a
recommendation and a chart-grounded trace.

### Candidate Rule Families

- diabetes plus persistently abnormal glucose-related observations
- coronary disease plus missing expected statin therapy
- asthma plus repeated rescue-medication or respiratory encounter patterns
- medication monitoring rules requiring both exposure and missing follow-up

### Planned Metrics

- patient-set precision
- patient-set recall
- patient-set F1
- citation validity
- grounded trace completeness
- unsupported-claim rate
- latency and token cost

### Dashboard Interpretation

Once implemented, Exp 5 should be read as a decision-support and visit-prep benchmark.
The important output is not just "which patients were found," but whether each finding is
grounded in both a cited authority and the patient's chart evidence.

### Status

Authority-source and rule-schema scaffolds exist, but no final medical rules have been
approved. The current files are:

- `experiments/healthcare/exp5_guideline_followup/authority_sources.md`
- `experiments/healthcare/exp5_guideline_followup/rule_schema.json`
- `experiments/healthcare/exp5_guideline_followup/rule_seeds.json`

Treat `rule_seeds.json` as review-needed examples only. Do not use it for clinical
claims, patient labels, or final benchmark scoring without clinician review.

## Future Public/Real-Data Research Track

The repo also contains planning notes for a later public/real-dataset research track:

- temporal risk prediction on real EHR data
- clinical note retrieval and grounded summarization
- multimodal chest X-ray grounding
- synthetic-to-real transfer

These are not the current Synthea dashboard experiments. Before running that track,
verify dataset access, licensing, credentials, and whether MIMIC/PhysioNet access is
approved on the machine doing the work.

## Current Dashboard Workflow

1. Open `Experiments`.
2. Choose the experiment you want to inspect.
3. Drill into an arm for that experiment.
4. Use the arm dashboard charts to compare runs.
5. Open answer rows for the run or arm when a score looks suspicious or interesting.

## Known Caveats

- Some historical experiments have run rows without model-answer rows.
- Old Exp 1 is retained for diagnosis but should not be used as the final temporal-decay claim.
- Generated result artifacts live on the Hetzner VM and should not be committed to the repo.
- This dashboard is private and should remain behind Cloudflare Access.
