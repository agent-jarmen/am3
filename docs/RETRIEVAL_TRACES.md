# Retrieval Traces

Retrieval traces are operator diagnostics for one search request. They explain
why candidates appeared, which branches contributed them, how graph or temporal
retrieval changed the candidate set, what the reranker saw, how scores changed,
and where time was spent.

They are different from JIT execution traces. `trace_execution_path` explores a
code symbol's likely runtime call neighborhood. Retrieval traces explain the
search pipeline itself.

## Why This Is Not Temporal.io Tracing

Agentic Memory's temporal retrieval path uses the SpacetimeDB temporal knowledge
graph through `TemporalBridge`. It is application-level retrieval logic, not a
Temporal.io workflow. Temporal.io tracing would show workflow activity spans only
if the search were implemented as Temporal.io workflows, which it is not.

The useful debug facts live inside the search stages:

- vector or text baseline candidates
- selected graph or temporal seed entities
- temporal graph request parameters and returned edges
- code graph neighborhood and PPR scores
- reranker input candidate ids and output scores
- final ordering and score components

## How To Request A Trace

Use the internal/full MCP surface only:

```text
debug_retrieval_trace(
  query="MCP connector approval",
  module="unified",
  limit=10,
  project_id=null,
  repo_id="jarmen423/agentic-memory",
  as_of=null,
  retrieval_policy="safe"
)
```

Supported `module` values are `unified`, `code`, `web`, and `conversation`.

Public marketplace/reviewer MCP mounts do not expose this tool. Normal search
tools stay concise and safe by default.

## Reading Scores

- `baseline_score`: the original vector or primary retrieval score.
- `dense_score`: dense/vector score when a retriever exposes it separately.
- `lexical_score`: lexical/text score when a retriever exposes it separately.
- `temporal_score`: temporal graph score from temporal retrieval.
- `ppr_score`: code graph Personalized PageRank score.
- `graph_score`: graph-derived score when a module exposes one without a more
  specific name.
- `rerank_score`: learned reranker score, usually from the hosted reranker.
- `final_score`: the score used for the final order.
- `final_score_source`: the signal that won final ordering, such as
  `rerank_score`, `graph_blend`, `temporal_score`, or `baseline_score`.

If reranking is enabled, `rerank_score` can become the final score even when the
candidate set came from temporal or graph retrieval. That means Cohere or a
fallback reranker ordered the already-generated candidates; it does not mean the
reranker found those candidates by itself.

## Safety Rules

Trace output is sanitized before it leaves the process:

- secrets and authorization-like fields are redacted
- long text and large lists are capped
- raw embeddings and provider request bodies are not recorded
- temporal and graph payloads are summarized as ids, safe labels, edge fields,
  scores, and timings
