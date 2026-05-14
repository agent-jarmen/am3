"""Structured retrieval tracing for operator-only search diagnostics.

This module captures *application-level* retrieval traces: what each search
branch tried, which candidates moved through graph/temporal/rerank stages, how
scores changed, and where time was spent. It is intentionally separate from the
JIT execution trace service, which explains likely code execution paths rather
than one retrieval request.

The trace object is safe-by-default for internal diagnostic output. It clips
large text fields, caps list sizes, and redacts common secret-bearing keys so a
future UI can render traces without exposing provider payloads or credentials.
"""

from __future__ import annotations

import re
import time
import uuid
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Iterator

from agentic_memory.core.request_context import get_request_id

TRACE_TEXT_LIMIT = 240
TRACE_LIST_LIMIT = 30
TRACE_SUMMARY_TEXT_LIMIT = 120
SECRET_KEY_PATTERN = re.compile(
    r"(api[_-]?key|authorization|bearer|credential|password|secret|token)",
    re.IGNORECASE,
)
SECRET_VALUE_PATTERN = re.compile(
    r"(?i)(bearer\s+[a-z0-9._\-]+|sk-[a-z0-9_\-]{12,}|token=[a-z0-9._\-]+|[a-z0-9_\-]{32,})"
)


def safe_summary(value: Any, *, limit: int = TRACE_SUMMARY_TEXT_LIMIT) -> str:
    """Return a compact, single-line representation for trace summaries.

    Args:
        value: Any displayable value.
        limit: Maximum characters to retain.

    Returns:
        Sanitized text with whitespace collapsed and an ellipsis marker when
        clipping occurs.
    """

    text = "" if value is None else str(value)
    collapsed = " ".join(text.split())
    if len(collapsed) <= limit:
        return collapsed
    return f"{collapsed[: max(0, limit - 15)]}...[truncated]"


def sanitize_trace_value(value: Any, *, key: str | None = None) -> Any:
    """Recursively sanitize a value before it is written into a trace.

    Args:
        value: The value to sanitize.
        key: Optional parent key. Secret-looking keys are redacted before
            inspecting the value.

    Returns:
        A JSON-serializable, capped, non-secret representation.
    """

    if key and SECRET_KEY_PATTERN.search(key):
        return "[redacted]"
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        redacted = SECRET_VALUE_PATTERN.sub("[redacted]", value)
        if len(redacted) <= TRACE_TEXT_LIMIT:
            return redacted
        return f"{redacted[: max(0, TRACE_TEXT_LIMIT - 15)]}...[truncated]"
    if isinstance(value, dict):
        return {
            str(child_key): sanitize_trace_value(child_value, key=str(child_key))
            for child_key, child_value in list(value.items())[:TRACE_LIST_LIMIT]
        }
    if isinstance(value, (list, tuple, set)):
        items = list(value)
        sanitized = [sanitize_trace_value(item) for item in items[:TRACE_LIST_LIMIT]]
        if len(items) > TRACE_LIST_LIMIT:
            sanitized.append({"truncated_count": len(items) - TRACE_LIST_LIMIT})
        return sanitized
    return safe_summary(value, limit=TRACE_TEXT_LIMIT)


def trace_result_id(row: dict[str, Any], *, fallback_prefix: str = "candidate") -> str:
    """Return a stable, non-secret identifier for one result-like row."""

    for key in (
        "source_id",
        "content_hash",
        "session_id",
        "sig",
        "path",
        "name",
        "research_question",
    ):
        value = row.get(key)
        if value:
            if key == "session_id" and row.get("turn_index") is not None:
                return f"{value}:{row.get('turn_index')}"
            return str(value)
    subject = (row.get("subject") or {}).get("name") if isinstance(row.get("subject"), dict) else None
    obj = (row.get("object") or {}).get("name") if isinstance(row.get("object"), dict) else None
    predicate = row.get("predicate")
    if subject or obj or predicate:
        return f"{subject or 'unknown'}:{predicate or 'RELATED_TO'}:{obj or 'unknown'}"
    return f"{fallback_prefix}:{abs(hash(safe_summary(row))) % 1_000_000}"


def score_components(row: dict[str, Any]) -> dict[str, float | str | None]:
    """Extract known score components from a search result row."""

    components: dict[str, float | str | None] = {}
    for key in (
        "baseline_score",
        "dense_score",
        "lexical_score",
        "temporal_score",
        "ppr_score",
        "graph_score",
        "rerank_score",
        "score",
        "final_score",
        "final_score_source",
    ):
        value = row.get(key)
        if value is None:
            continue
        if key.endswith("_source"):
            components[key] = str(value)
        else:
            components[key if key != "score" else "final_score"] = float(value or 0.0)
    if "final_score_source" not in components:
        if row.get("rerank_score") is not None:
            components["final_score_source"] = "rerank_score"
        elif row.get("ppr_score") is not None:
            components["final_score_source"] = "graph_blend"
        elif row.get("temporal_score") is not None:
            components["final_score_source"] = "temporal_score"
        elif row.get("baseline_score") is not None:
            components["final_score_source"] = "baseline_score"
    return components


@dataclass(slots=True)
class RetrievalTrace:
    """Request-scoped retrieval trace assembled by search modules.

    Attributes:
        module: Retrieval module being traced: ``code``, ``web``,
            ``conversation``, or ``unified``.
        query: User query, clipped for diagnostics.
        repo_id: Optional code repository scope.
        project_id: Optional memory project scope.
        as_of: Optional temporal cutoff.
        request_id: Request correlation id when the surrounding app set one.
        trace_id: Unique id for this trace.
    """

    module: str
    query: str
    repo_id: str | None = None
    project_id: str | None = None
    as_of: str | None = None
    request_id: str | None = None
    trace_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    retrieval_branches_attempted: list[dict[str, Any]] = field(default_factory=list)
    candidate_counts: dict[str, int] = field(default_factory=dict)
    candidates: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    seed_entities: list[dict[str, Any]] = field(default_factory=list)
    graph_temporal_results: list[dict[str, Any]] = field(default_factory=list)
    reranker_inputs: list[dict[str, Any]] = field(default_factory=list)
    reranker_outputs: list[dict[str, Any]] = field(default_factory=list)
    final_results: list[dict[str, Any]] = field(default_factory=list)
    timings_ms: dict[str, float] = field(default_factory=dict)
    fallback_skip_reasons: list[dict[str, Any]] = field(default_factory=list)
    errors: list[dict[str, Any]] = field(default_factory=list)
    submodule_traces: list[dict[str, Any]] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        """Fill request metadata that was not supplied by the caller."""

        if self.request_id is None:
            self.request_id = get_request_id()
        self.query = safe_summary(self.query, limit=TRACE_TEXT_LIMIT)

    @contextmanager
    def stage(self, name: str) -> Iterator[None]:
        """Measure one retrieval stage and store elapsed milliseconds."""

        start = time.perf_counter()
        try:
            yield
        finally:
            self.timings_ms[name] = self.timings_ms.get(name, 0.0) + (
                (time.perf_counter() - start) * 1000.0
            )

    def branch(self, name: str, *, status: str = "attempted", **details: Any) -> None:
        """Record that a retrieval branch was attempted, skipped, or applied."""

        self.retrieval_branches_attempted.append(
            {
                "name": name,
                "status": status,
                "details": sanitize_trace_value(details),
            }
        )

    def count(self, name: str, count: int) -> None:
        """Store a named candidate count."""

        self.candidate_counts[name] = int(count)

    def add_candidates(self, branch: str, rows: list[dict[str, Any]], *, limit: int = 10) -> None:
        """Record safe candidate snapshots for one branch."""

        snapshots: list[dict[str, Any]] = []
        for row in rows[:limit]:
            snapshots.append(
                {
                    "id": trace_result_id(row),
                    "summary": safe_summary(row.get("text") or row.get("content") or row.get("name")),
                    "source_kind": row.get("source_kind") or row.get("node_labels") or row.get("labels"),
                    "project_id": row.get("project_id"),
                    "repo_id": row.get("repo_id"),
                    "scores": score_components(row),
                }
            )
        if len(rows) > limit:
            snapshots.append({"truncated_count": len(rows) - limit})
        self.candidates[branch] = sanitize_trace_value(snapshots)

    def add_seed_entities(
        self,
        *,
        source: str,
        seeds: list[dict[str, Any]] | list[str],
        project_id: str | None = None,
    ) -> None:
        """Record selected temporal seed entities and where they came from."""

        self.seed_entities.append(
            sanitize_trace_value(
                {
                    "source": source,
                    "project_id": project_id,
                    "seeds": seeds,
                    "count": len(seeds),
                }
            )
        )

    def add_temporal_results(
        self,
        rows: list[dict[str, Any]],
        *,
        project_id: str | None = None,
        limit: int = 10,
    ) -> None:
        """Record normalized temporal graph edges returned by retrieval."""

        for row in rows[:limit]:
            self.graph_temporal_results.append(
                sanitize_trace_value(
                    {
                        "subject": (row.get("subject") or {}).get("name"),
                        "predicate": row.get("predicate"),
                        "object": (row.get("object") or {}).get("name"),
                        "source_kind": row.get("source_kind")
                        or ((row.get("evidence") or [{}])[0]).get("sourceKind"),
                        "source_id": row.get("source_id")
                        or ((row.get("evidence") or [{}])[0]).get("sourceId"),
                        "project_id": row.get("project_id") or project_id,
                        "confidence": row.get("confidence"),
                        "relevance": row.get("relevance"),
                        "temporal_score": row.get("temporal_score") or row.get("retrievalScore"),
                    }
                )
            )
        if len(rows) > limit:
            self.graph_temporal_results.append({"truncated_count": len(rows) - limit})

    def add_graph_results(self, rows: list[dict[str, Any]], *, limit: int = 20) -> None:
        """Record safe code-graph edge summaries used by graph reranking."""

        for row in rows[:limit]:
            self.graph_temporal_results.append(sanitize_trace_value(row))
        if len(rows) > limit:
            self.graph_temporal_results.append({"truncated_count": len(rows) - limit})

    def add_reranker_inputs(self, rows: list[dict[str, Any]], documents: list[str]) -> None:
        """Record the document ids and safe summaries sent to the reranker."""

        inputs: list[dict[str, Any]] = []
        for index, document in enumerate(documents[:TRACE_LIST_LIMIT]):
            row = rows[index] if index < len(rows) else {}
            inputs.append(
                {
                    "index": index,
                    "id": trace_result_id(row, fallback_prefix="rerank"),
                    "summary": safe_summary(document),
                }
            )
        if len(documents) > TRACE_LIST_LIMIT:
            inputs.append({"truncated_count": len(documents) - TRACE_LIST_LIMIT})
        self.reranker_inputs.extend(sanitize_trace_value(inputs))

    def add_reranker_outputs(
        self,
        *,
        rows: list[dict[str, Any]],
        scores: list[Any],
    ) -> None:
        """Record reranker output scores by candidate id."""

        outputs: list[dict[str, Any]] = []
        for score in scores[:TRACE_LIST_LIMIT]:
            index = int(getattr(score, "index", -1))
            row = rows[index] if 0 <= index < len(rows) else {}
            outputs.append(
                {
                    "index": index,
                    "id": trace_result_id(row, fallback_prefix="rerank"),
                    "rerank_score": float(getattr(score, "relevance_score", 0.0) or 0.0),
                }
            )
        if len(scores) > TRACE_LIST_LIMIT:
            outputs.append({"truncated_count": len(scores) - TRACE_LIST_LIMIT})
        self.reranker_outputs.extend(outputs)

    def add_final_results(self, rows: list[dict[str, Any]], *, limit: int = 20) -> None:
        """Record final result ordering and score components."""

        self.final_results = [
            sanitize_trace_value(
                {
                    "rank": index + 1,
                    "id": trace_result_id(row, fallback_prefix="final"),
                    "source_kind": row.get("source_kind") or row.get("labels"),
                    "project_id": row.get("project_id"),
                    "repo_id": row.get("repo_id"),
                    "summary": safe_summary(row.get("text") or row.get("content") or row.get("excerpt")),
                    "score_components": score_components(row),
                }
            )
            for index, row in enumerate(rows[:limit])
        ]
        if len(rows) > limit:
            self.final_results.append({"truncated_count": len(rows) - limit})

    def fallback(self, reason: str, **details: Any) -> None:
        """Record a fallback or skip reason without marking it as fatal."""

        self.fallback_skip_reasons.append(
            {
                "reason": reason,
                "details": sanitize_trace_value(details),
            }
        )

    def error(self, error: BaseException | str, *, reason: str | None = None) -> None:
        """Record a redacted error for diagnostic output."""

        self.errors.append(
            {
                "type": type(error).__name__ if isinstance(error, BaseException) else "Error",
                "reason": reason,
                "message": sanitize_trace_value(str(error)),
            }
        )

    def add_subtrace(self, trace: "RetrievalTrace") -> None:
        """Attach a capped child trace summary to a unified trace."""

        self.submodule_traces.append(trace.to_summary())

    def to_summary(self) -> dict[str, Any]:
        """Return a compact summary suitable for embedding in parent traces."""

        return sanitize_trace_value(
            {
                "trace_id": self.trace_id,
                "module": self.module,
                "candidate_counts": self.candidate_counts,
                "branches": self.retrieval_branches_attempted,
                "timings_ms": self.timings_ms,
                "fallback_skip_reasons": self.fallback_skip_reasons,
                "errors": self.errors,
                "final_results": self.final_results[:10],
            }
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize the full sanitized trace for internal debug surfaces."""

        return sanitize_trace_value(
            {
                "trace_id": self.trace_id,
                "request_id": self.request_id,
                "module": self.module,
                "query": self.query,
                "repo_id": self.repo_id,
                "project_id": self.project_id,
                "as_of": self.as_of,
                "retrieval_branches_attempted": self.retrieval_branches_attempted,
                "candidate_counts": self.candidate_counts,
                "candidates": self.candidates,
                "selected_graph_temporal_seed_entities": self.seed_entities,
                "graph_temporal_results": self.graph_temporal_results,
                "reranker_inputs": self.reranker_inputs,
                "reranker_outputs": self.reranker_outputs,
                "final_results": self.final_results,
                "per_stage_timings_ms": self.timings_ms,
                "fallback_skip_reasons": self.fallback_skip_reasons,
                "errors": self.errors,
                "submodule_traces": self.submodule_traces,
                "metadata": self.metadata,
            }
        )
