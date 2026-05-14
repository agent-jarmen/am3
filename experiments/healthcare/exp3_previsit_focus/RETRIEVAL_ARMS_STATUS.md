# Exp 3 Retrieval Arms Status

Last updated: 2026-04-24

## Implemented

The Exp 3 runner now supports retrieval-built context arms in addition to the
two fixed context baselines.

Supported `--context-arm` values:

- `curated_snapshot_oracle`
- `full_raw_chart_until_visit`
- `graph_only`
- `vector_only`
- `vector_rerank`
- `graph_vector`
- `graph_temporal`
- `graph_vector_temporal`
- `everything_rerank`

Implementation files:

- `D:\code\agentic-memory\experiments\healthcare\exp3_previsit_focus.py`
- `D:\code\agentic-memory\experiments\healthcare\exp3_retrieval_context.py`

## Retrieval Design

The retrieval arms keep the answer model fixed and vary only the context packet
sent to Kimi.

The retrieval path is patient-scoped and time-sliced:

- task `patient_id` selects the patient
- task `snapshot_date` prevents intentional post-visit leakage
- graph arms pull pre-visit `Memory:Healthcare` rows from Neo4j
- vector arms score the patient's own embedded pre-visit rows with Nemotron
  query embeddings
- temporal arms attempt to merge SpacetimeDB PPR rows when the temporal bridge
  is configured
- rerank arms use the shared reranker on retrieved context snippets when
  reranking env is configured

## Pilot Runs

All pilot runs used:

- task file: `experiments/healthcare/tasks/exp3_tasks_mid_fhirfix_rawbaseline.json`
- task limit: `1`
- model: `kimi-k2.6`
- reasoning effort: `none`
- max tokens: `900`
- Hetzner Neo4j URI override: `bolt://127.0.0.1:7687`

Pilot result artifacts:

- `graph_only`
  - remote: `/root/agentic-memory/experiments/healthcare/results/exp3_previsit_focus_20260424_002238.json`
  - local scored: `D:\code\agentic-memory\experiments\healthcare\results\exp3_previsit_focus_20260424_002238_scored.json`
  - `parse_success_rate = 1.0`
  - `mean_exp3_focus_score = 0.3167`
  - `retrieved_items = 33`
- `vector_only`
  - remote: `/root/agentic-memory/experiments/healthcare/results/exp3_previsit_focus_20260424_002547.json`
  - local scored: `D:\code\agentic-memory\experiments\healthcare\results\exp3_previsit_focus_20260424_002547_scored.json`
  - `parse_success_rate = 1.0`
  - `mean_exp3_focus_score = 0.3167`
  - `retrieved_items = 33`
- `graph_vector`
  - remote: `/root/agentic-memory/experiments/healthcare/results/exp3_previsit_focus_20260424_002657.json`
  - local scored: `D:\code\agentic-memory\experiments\healthcare\results\exp3_previsit_focus_20260424_002657_scored.json`
  - `parse_success_rate = 1.0`
  - `mean_exp3_focus_score = 0.1972`
  - `retrieved_items = 33`
- `graph_temporal`
  - remote: `/root/agentic-memory/experiments/healthcare/results/exp3_previsit_focus_20260424_002739.json`
  - local scored: `D:\code\agentic-memory\experiments\healthcare\results\exp3_previsit_focus_20260424_002739_scored.json`
  - `parse_success_rate = 1.0`
  - `mean_exp3_focus_score = 0.4139`
  - temporal bridge was not actually active

## Active Full Run

Remaining full retrieval-arm runs are executing sequentially on Hetzner:

```bash
pgrep -af 'run_exp3_remaining_arms|exp3_previsit_focus.py'
tail -f /root/logs/exp3_remaining_arms_20260424.log
```

Per-arm logs:

- `/root/logs/exp3_vector_only_full_20260424.log`
- `/root/logs/exp3_vector_rerank_full_20260424.log`
- `/root/logs/exp3_graph_vector_full_20260424.log`
- `/root/logs/exp3_graph_vector_temporal_full_20260424.log`
- `/root/logs/exp3_everything_rerank_full_20260424.log`

Expected output directory:

- `/root/agentic-memory/experiments/healthcare/results`

## Current Configuration Notes

Current Hetzner retrieval configuration:

- Neo4j is the local Docker container at `bolt://127.0.0.1:7687`.
- Temporal bridge settings are loaded from the repo-root `.env`.
- Query embeddings use `nvidia/llama-nemotron-embed-vl-1b-v2:free`.
- Rerank arms use OpenRouter rerank with `cohere/rerank-v3.5`.
- `vector_rerank` one-task pilot applied reranking successfully.
- `everything_rerank` initially exposed an empty-context bug because its arm
  name did not contain `graph`, `vector`, or `temporal`; this was fixed by
  explicit arm-component mapping in `exp3_retrieval_context.py`.

Do not treat old `everything_rerank` pilot artifacts before the component-map
fix as meaningful benchmark results.

## Next Steps

1. Watch the remaining full-arm orchestrator finish.
2. Confirm every new full run has a scored artifact.
3. Confirm dashboard refresh completed after each arm.
4. Compare arms with the caveat that the current unsupported-evidence metric is
   still a provisional lexical proxy.
