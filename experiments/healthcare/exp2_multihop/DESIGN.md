# Exp 2 Design Notes

## Purpose

`Exp 2` now asks whether multi-hop reasoning over the healthcare graph is
better handled by explicit graph traversal than by a vector-only baseline
across a broader, mined benchmark set.

Typical question shapes:

- condition + medication → patient cohort
- condition + medication → patient cohort → provider attribution

That keeps the benchmark grounded in real graph joins instead of a tiny
hand-picked list of examples.

## Task Generation Strategy

The rebuilt Exp 2 generator no longer relies on a few exact hard-coded pairs.
Instead it:

1. defines readable condition and medication families
2. finds which families actually have support in the corrected dataset
3. computes real overlap pairs
4. filters those pairs by patient/provider support thresholds
5. applies simple diversity caps so one common family does not dominate
6. emits both patient and provider task variants

This makes the benchmark larger and harder to overfit by inspection.

## Query Embedding Contract

The corrected healthcare corpus embeddings were built with:

- `nvidia/llama-nemotron-embed-vl-1b-v2`

Therefore the vector-only query side must use the same model family.

Current query embedding path:

- OpenRouter embeddings endpoint
- model:
  - `nvidia/llama-nemotron-embed-vl-1b-v2:free`

Relevant code:

- `D:\code\agentic-memory\experiments\healthcare\exp2_multihop.py`

## Data Flow

1. load or generate deterministic multihop task JSON
2. run one or more retrieval arms such as:
   - `graph_only`
   - `vector_only`
   - `graph_vector`
3. compare retrieved entity ids to deterministic ground truth
4. aggregate precision / recall / F1 and latency

## Current Hybrid Logic

The current `graph_vector` arm is intentionally conservative.

Why:
the earlier hybrid union degraded precision by letting vector-only false
positives leak into otherwise-correct graph answer sets.

Current behavior:

- if `graph_only` returns candidates, the hybrid arm keeps that graph answer
  set and only merges overlapping vector evidence into those same entities
- if the graph returns nothing, the hybrid arm falls back to vector candidates

So the hybrid arm is currently a graph-anchored hybrid, not a blind union.

## Important Files

- `D:\code\agentic-memory\experiments\healthcare\exp2_multihop.py`
- `D:\code\agentic-memory\experiments\healthcare\eval_runner.py`
- `D:\code\agentic-memory\experiments\healthcare\qa_generator.py`
- `D:\code\agentic-memory\src\agentic_memory\core\connection.py`

## Temporal Note

Temporal retrieval is **not** the main story for the current `Exp 2` task
family.

These tasks are mostly cross-sectional cohort joins such as:

- condition + medication
- condition + abnormal latest observation

Temporal validation only really becomes central when the task label itself is
time-dependent, for example:

- active medication *as of* a date
- no follow-up within `X` days
- latest abnormal finding before a visit
- condition progression over time

So for now:

- `Exp 1` remains the main temporal benchmark
- `Exp 2` should treat temporal as a secondary exploratory arm, not a required
  headline comparison

## Known Benchmark Caveat

`Exp 2` is stronger now, but it still is not the full production retrieval
stack benchmark.

Important current caveats:

- rerank layers only matter if a real rerank backend is configured
- temporal validation is expensive and not clearly aligned with every current
  `Exp 2` task
- the strongest clean comparison today is still:
  - `graph_only`
  - `vector_only`
  - `graph_vector`

So it should be treated as the main structured multihop retrieval benchmark,
but not yet the final external proof for every part of the complete system.
