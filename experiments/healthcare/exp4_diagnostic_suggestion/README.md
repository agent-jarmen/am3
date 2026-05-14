# Exp 4: Time-Sliced Diagnostic Suggestion

Exp 4 is planned as the next longitudinal clinical synthesis benchmark after
Exp 3. It freezes a patient's chart at a candidate diagnostic encounter and
asks a fixed answer model for the most likely diagnostic direction, a short
differential, supporting evidence, and reasonable next steps.

This folder now contains the first runnable Exp 4 pipeline. Candidate mining
still comes first, but approved mined anchors can now be converted into task
fixtures, run through the fixed answer model, scored, and loaded into the
dashboard.

## Current Groundwork

- `mine_candidates.py`
  - scans first-onset condition events in the healthcare Neo4j graph
  - filters out vague/admin condition labels
  - requires enough prior chart context
  - requires same-day anchor visit evidence
  - requires follow-up rows inside the configured future window
  - writes a JSON report and a markdown summary
- `generate_tasks.py`
  - reads the mining report
  - keeps the approved mixed clinical family set
  - hides the target diagnosis from visible context
  - optionally hydrates the full pre-anchor chart from Neo4j on Hetzner
- `run.py`
  - runs one context arm through the shared OpenCode Go / Kimi execution path
  - supports fixed chart baselines and the existing retrieval arms
- `score_results.py`
  - computes heuristic Exp 4 diagnostic-suggestion scores
  - writes scored result bundles compatible with the dashboard refresh path

## Hetzner Commands

Run a focused early slice from the healthcare experiment host:

```bash
cd /root/agentic-memory
python3 experiments/healthcare/exp4_diagnostic_suggestion/mine_candidates.py \
  --ensure-indexes \
  --limit 5000 \
  --followup-days 60
```

Run the current stratified mining pass across later condition slices:

```bash
cd /root/agentic-memory
python3 experiments/healthcare/exp4_diagnostic_suggestion/mine_candidates.py \
  --ensure-indexes \
  --limit 3000 \
  --offsets 0,10000,20000,30000,40000,50000,60000,70000 \
  --followup-days 60
```

Output defaults to:

```text
experiments/healthcare/exp4_diagnostic_suggestion/generated/
```

Generate the first approved mixed-family task file:

```bash
cd /root/agentic-memory
python3 experiments/healthcare/exp4_diagnostic_suggestion/generate_tasks.py \
  --hydrate-full-chart \
  --max-tasks 75 \
  --max-per-family 15 \
  --output experiments/healthcare/tasks/exp4_diagnostic_suggestion_mixed_v1.json
```

The current mining report supports 48 tasks across the approved mixed family
set. That is less than the requested 75 because some approved families have
fewer viable anchors in the mined slice.

Run a 10-task pilot for one arm:

```bash
python3 experiments/healthcare/exp4_diagnostic_suggestion/run.py \
  --tasks-file experiments/healthcare/tasks/exp4_diagnostic_suggestion_mixed_v1.json \
  --context-arm graph_vector_temporal \
  --task-limit 10 \
  --verbose
```

Score and refresh the dashboard:

```bash
python3 experiments/healthcare/exp4_diagnostic_suggestion/score_results.py \
  --tasks-file experiments/healthcare/tasks/exp4_diagnostic_suggestion_mixed_v1.json \
  --results-file experiments/healthcare/results/<exp4_result>.json

python3 experiments/healthcare/dashboard/refresh_dashboard.py \
  --result-file experiments/healthcare/results/<exp4_result>_scored.json
```

## What Counts As Ready

Exp 4 is not ready to run until the mining report shows enough candidate
diagnosis families whose same-day rows look like plausible complaint or
diagnostic encounters, not merely administrative diagnosis coding.

The first stratified report found hundreds of viable anchors, so the next
decision is no longer "does the graph contain enough examples?" It is "which
diagnosis families are clinically meaningful enough to become final task
families?"

## Current Approved Family Set

The v1 mixed clinical set is:

- diabetic renal disease
- COPD / pulmonary emphysema
- stroke
- lung cancer
- colon polyp / colon cancer
- pneumonia

The generator excludes trauma/fracture/laceration, pregnancy, and
administrative diagnosis families.
