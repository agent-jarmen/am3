"""Research/web retrieval helpers for temporal-first public retrieval.

The public product contract for research memory is now:

- dense/vector retrieval may still seed the candidate set,
- temporal graph retrieval is the authoritative ranking path, and
- public/hosted callers must receive an explicit failure when the temporal path
  cannot run instead of a success-looking dense fallback.

Internal callers can still decide how to handle the raised
``TemporalRetrievalRequiredError``; this module no longer hides that failure by
quietly returning baseline rows.
"""

from __future__ import annotations

import logging
from contextlib import contextmanager
from typing import Any

from agentic_memory.core.request_context import get_request_id
from agentic_memory.server.reranking import (
    build_yaml_card,
    candidate_limit_for_domain,
    rerank_documents,
)
from agentic_memory.server.retrieval_trace import RetrievalTrace
from agentic_memory.server.temporal_contract import TemporalRetrievalRequiredError
from agentic_memory.tenant_scope import temporal_project_id
from agentic_memory.temporal.seeds import (
    collect_seed_entities,
    extract_query_seed_entities,
    parse_as_of_to_micros,
)
from agentic_memory.web.pipeline import ResearchIngestionPipeline

logger = logging.getLogger(__name__)


def filter_rows_as_of(rows: list[dict[str, Any]], as_of: str | None) -> list[dict[str, Any]]:
    """Filter research rows by string compare on ``ingested_at``."""

    if as_of is None:
        return rows
    return [row for row in rows if (row.get("ingested_at") or "") <= as_of]


MAX_TEMPORAL_PROJECT_FANOUT = 3


def ranked_project_ids(
    rows: list[dict[str, Any]],
    *,
    explicit_project_id: str | None = None,
    max_projects: int = MAX_TEMPORAL_PROJECT_FANOUT,
) -> list[str]:
    """Return project ids worth querying in the temporal graph.

    Broad memory search should not hard-filter by project before retrieval:
    doing so hides correct memories that were captured under a neighboring
    project. Instead, the dense baseline proposes likely project scopes, then
    temporal retrieval fans out across the strongest candidates. An explicit
    ``project_id`` still wins and acts as a precision filter.

    Args:
        rows: Dense/vector baseline rows containing optional ``project_id`` and
            ``score`` fields.
        explicit_project_id: Caller-supplied project filter, if any.
        max_projects: Maximum inferred projects to return for broad search.

    Returns:
        Ordered list of project ids to query, strongest first.
    """

    if explicit_project_id:
        return [explicit_project_id]

    project_scores: dict[str, float] = {}
    for row in rows:
        project_id = row.get("project_id")
        if not project_id:
            continue
        key = str(project_id)
        project_scores[key] = project_scores.get(key, 0.0) + float(row.get("score", 1.0) or 1.0)
    ordered = sorted(project_scores.items(), key=lambda item: (-item[1], item[0]))
    return [project_id for project_id, _score in ordered[:max(1, max_projects)]]


def dominant_project_id(rows: list[dict[str, Any]]) -> str | None:
    """Pick the strongest project_id for backwards-compatible callers/tests."""

    project_ids = ranked_project_ids(rows, max_projects=1)
    return project_ids[0] if project_ids else None


def _annotate_rows(
    rows: list[dict[str, Any]],
    *,
    mode: str,
    temporal_applied: bool,
    candidate_sources: list[str],
    rerank_response,
    notes: list[str],
    project_scope: str,
    candidate_project_ids: list[str],
) -> list[dict[str, Any]]:
    """Attach stable retrieval provenance to research rows."""

    annotated: list[dict[str, Any]] = []
    for row in rows:
        enriched = dict(row)
        enriched["final_score"] = float(enriched.get("score", 0.0) or 0.0)
        if enriched.get("rerank_score") is not None:
            enriched["final_score_source"] = "rerank_score"
        elif enriched.get("temporal_score") is not None:
            enriched["final_score_source"] = "temporal_score"
        else:
            enriched["final_score_source"] = "baseline_score"
        enriched["retrieval_provenance"] = {
            "module": "web",
            "mode": mode,
            "temporal_applied": temporal_applied,
            "candidate_sources": list(candidate_sources),
            "reranker_applied": bool(rerank_response.applied),
            "reranker_provider": rerank_response.provider,
            "reranker_model": rerank_response.model,
            "reranker_fallback_reason": rerank_response.fallback_reason,
            "reranker_abstained": bool(rerank_response.abstained),
            "project_scope": project_scope,
            "candidate_project_ids": list(candidate_project_ids),
            "notes": list(notes),
        }
        annotated.append(enriched)
    return annotated


def _serialize_research_card(row: dict[str, Any]) -> str:
    """Serialize one research candidate for hosted reranking."""

    if row.get("temporal_applied"):
        return build_yaml_card(
            [
                ("domain", "research"),
                ("candidate_kind", row.get("source_kind") or "research_temporal_hit"),
                ("subject", (row.get("subject") or {}).get("name")),
                ("predicate", row.get("predicate")),
                ("object", (row.get("object") or {}).get("name")),
                ("source_id", row.get("source_id")),
                ("source_authority", row.get("source_authority")),
                ("effective_date", row.get("effective_date")),
                ("jurisdiction", row.get("jurisdiction")),
                ("excerpt", row.get("text") or ""),
            ]
        )

    return build_yaml_card(
        [
            ("domain", "research"),
            ("candidate_kind", row.get("source_kind") or "research_baseline_hit"),
            ("question", row.get("research_question")),
            ("source_agent", row.get("source_agent")),
            ("source_key", row.get("source_key")),
            ("project_id", row.get("project_id")),
            ("source_authority", row.get("source_authority")),
            ("effective_date", row.get("effective_date")),
            ("jurisdiction", row.get("jurisdiction")),
            ("node_labels", row.get("node_labels") or []),
            ("excerpt", row.get("text") or ""),
        ]
    )


def _apply_research_rerank(
    query: str,
    rows: list[dict[str, Any]],
    *,
    limit: int,
    high_stakes: bool = False,
    trace: RetrievalTrace | None = None,
) -> tuple[list[dict[str, Any]], Any]:
    """Rerank research rows and preserve baseline/temporal provenance."""

    if not rows:
        response = rerank_documents(query, [])
        return [], response

    serialized = [_serialize_research_card(row) for row in rows]
    if trace is not None:
        trace.count("reranker_input_documents", len(serialized))
        trace.add_reranker_inputs(rows, serialized)
    with trace.stage("web.rerank") if trace is not None else _null_stage():
        response = rerank_documents(query, serialized, high_stakes=high_stakes)
    if trace is not None:
        trace.branch(
            "reranker",
            status="applied" if response.applied else "skipped",
            provider=response.provider,
            model=response.model,
            fallback_reason=response.fallback_reason,
            abstained=response.abstained,
        )
        trace.add_reranker_outputs(rows=rows, scores=list(response.scores or []))
    if not response.applied or response.abstained or not response.scores:
        return rows[:limit], response

    scored_rows: list[dict[str, Any]] = []
    by_index = {score.index: score.relevance_score for score in response.scores}
    for index, row in enumerate(rows):
        if index not in by_index:
            continue
        enriched = dict(row)
        enriched["rerank_score"] = by_index[index]
        enriched["score"] = by_index[index]
        enriched["final_score"] = by_index[index]
        enriched["final_score_source"] = "rerank_score"
        scored_rows.append(enriched)

    ordered = sorted(
        scored_rows,
        key=lambda row: (
            -float(row.get("rerank_score", 0.0) or 0.0),
            -float(row.get("temporal_score", 0.0) or 0.0),
            -float(row.get("baseline_score", 0.0) or 0.0),
            str(row.get("source_id") or row.get("content_hash") or ""),
        ),
    )
    return ordered[:limit], response


@contextmanager
def _null_stage():
    """No-op context manager used when a caller did not request tracing."""

    yield


def _normalize_temporal_results(
    temporal_results: list[dict[str, Any]],
    *,
    project_id: str | None,
) -> list[dict[str, Any]]:
    """Normalize temporal graph payloads into a stable research-row shape."""

    normalized: list[dict[str, Any]] = []
    for ranked in temporal_results:
        confidence = float(ranked.get("confidence", 0.0) or 0.0)
        relevance = float(ranked.get("relevance", 0.0) or 0.0)
        retrieval_score = ranked.get("retrievalScore")
        temporal_score = (
            float(retrieval_score)
            if retrieval_score is not None
            else confidence * relevance
        )
        evidence = (ranked.get("evidence") or [{}])[0]
        normalized.append(
            {
                "text": str(evidence.get("rawExcerpt") or ""),
                "score": temporal_score,
                "temporal_score": temporal_score,
                "graph_score": temporal_score,
                "baseline_score": None,
                "temporal_applied": True,
                "subject": ranked.get("subject") or {},
                "predicate": ranked.get("predicate") or "RELATED_TO",
                "object": ranked.get("object") or {},
                "confidence": confidence,
                "relevance": relevance,
                "source_kind": str(evidence.get("sourceKind") or "research"),
                "source_id": str(
                    evidence.get("sourceId")
                    or f"{(ranked.get('subject') or {}).get('name', 'unknown')}:{ranked.get('predicate', 'RELATED_TO')}:{(ranked.get('object') or {}).get('name', 'unknown')}"
                ),
                "project_id": project_id,
                "source_authority": evidence.get("authority"),
                "effective_date": evidence.get("effectiveDate"),
                "jurisdiction": evidence.get("jurisdiction"),
            }
        )
    return normalized


def search_research(
    pipeline: ResearchIngestionPipeline,
    *,
    query: str,
    limit: int,
    as_of: str | None,
    project_id: str | None = None,
    account_id: str | None = None,
    high_stakes: bool = False,
    trace: RetrievalTrace | None = None,
) -> list[dict[str, Any]]:
    """Run research retrieval with temporal graph ranking as the required path.

    Dense/vector search still generates the initial candidate window because the
    temporal graph needs seeds to walk from. When ``project_id`` is omitted,
    broad search fans out across the strongest project scopes found in that
    baseline instead of choosing one dominant project and discarding the rest.
    Once a baseline exists, the temporal path is required for any caller relying
    on the public research retrieval contract. If the bridge is unavailable, no
    project scope can be inferred, no temporal seeds can be produced, or the
    bridge returns no results, this function raises
    ``TemporalRetrievalRequiredError``.
    """

    safe_limit = max(1, int(limit))
    candidate_limit = candidate_limit_for_domain("web", default=max(safe_limit, 30))
    if trace is not None:
        trace.branch(
            "vector_baseline",
            account_id=account_id,
            project_id=project_id,
            as_of=as_of,
            candidate_limit=candidate_limit,
        )

    with trace.stage("web.embedding") if trace is not None else _null_stage():
        embedding = pipeline._embedder.embed(query)
    with trace.stage("web.vector_query") if trace is not None else _null_stage():
        with pipeline._conn.session() as session:  # type: ignore[attr-defined]
            baseline_results = session.run(
                """
                CALL db.index.vector.queryNodes('research_embeddings', $limit, $embedding)
                YIELD node, score
                WITH node, score
                WHERE ($account_id IS NULL OR node.account_id = $account_id)
                  AND ($project_id IS NULL OR node.project_id = $project_id)
                RETURN
                    node.text AS text,
                    node.source_agent AS source_agent,
                    node.research_question AS research_question,
                    node.confidence AS confidence,
                    node.source_key AS source_key,
                    node.content_hash AS content_hash,
                    node.account_id AS account_id,
                    node.project_id AS project_id,
                    node.ingested_at AS ingested_at,
                    node.entities AS entities,
                    node.entity_types AS entity_types,
                    labels(node) AS node_labels,
                    score
                ORDER BY score DESC
                """,
                limit=candidate_limit,
                embedding=embedding,
                account_id=account_id,
                project_id=project_id,
            ).data()
    if trace is not None:
        trace.count("web.vector_baseline_raw", len(baseline_results))

    baseline_results = filter_rows_as_of(baseline_results, as_of)
    if trace is not None:
        trace.count("web.vector_baseline_after_as_of", len(baseline_results))
    if not baseline_results:
        if trace is not None:
            trace.fallback("empty_vector_baseline", as_of=as_of)
        return []

    baseline_rows = []
    for row in baseline_results:
        enriched = dict(row)
        enriched["baseline_score"] = float(row.get("score", 0.0) or 0.0)
        enriched["temporal_score"] = None
        enriched["temporal_applied"] = False
        enriched["source_kind"] = (
            "research_finding"
            if "Finding" in (row.get("node_labels") or [])
            else "research_chunk"
        )
        enriched["source_id"] = str(
            row.get("content_hash") or row.get("research_question") or row.get("text") or ""
        )
        baseline_rows.append(enriched)
    if trace is not None:
        trace.add_candidates("web.vector_baseline", baseline_rows)

    bridge = pipeline.__dict__.get("_temporal_bridge") if hasattr(pipeline, "__dict__") else None
    candidate_project_ids = ranked_project_ids(
        baseline_rows,
        explicit_project_id=project_id,
    )
    project_scope = "explicit_project_id" if project_id else "inferred_project_fanout"
    candidate_rows: list[dict[str, Any]] = []
    mode = "temporal_graph"
    temporal_applied = True
    notes: list[str] = []
    temporal_errors: list[tuple[str, str]] = []
    if trace is not None:
        trace.metadata["candidate_project_ids"] = list(candidate_project_ids)
        trace.metadata["project_scope"] = project_scope
        trace.branch(
            "temporal_bridge",
            status="available" if bridge is not None and bridge.is_available() else "unavailable",
            candidate_project_ids=candidate_project_ids,
            project_scope=project_scope,
        )

    def _raise_temporal_error(*, reason: str, message: str, error_type: str | None = None) -> None:
        if trace is not None:
            trace.fallback(reason, project_id=project_id, candidate_project_ids=candidate_project_ids)
            trace.error(error_type or message, reason=reason)
        logger.info(
            "web_search_fallback",
            extra={
                "event": "temporal_fallback",
                "request_id": get_request_id(),
                "memory_module": "web",
                "provider": getattr(pipeline._embedder, "provider", None),
                "fallback": reason,
                "error_type": error_type,
            },
        )
        raise TemporalRetrievalRequiredError(
            module="web",
            reason=reason,
            message=message,
            details={
                "project_id": project_id,
                "candidate_project_ids": list(candidate_project_ids),
                "as_of": as_of,
            },
        )

    if bridge is None or not bridge.is_available():
        _raise_temporal_error(
            reason="temporal_bridge_unavailable",
            message="Temporal research retrieval is required, but the temporal bridge is unavailable.",
        )

    if not candidate_project_ids:
        _raise_temporal_error(
            reason="missing_project_scope",
            message="Temporal research retrieval is required, but no project-scoped research context could be inferred.",
        )

    query_seed_entities: list[dict[str, Any]] | None = None
    any_seed_entities = False
    for candidate_project_id in candidate_project_ids:
        project_rows = [
            row for row in baseline_rows if str(row.get("project_id") or "") == candidate_project_id
        ]
        seeds = collect_seed_entities(project_rows, limit=5)
        if not seeds:
            if query_seed_entities is None:
                try:
                    query_seed_entities = extract_query_seed_entities(
                        query,
                        pipeline._extractor,  # type: ignore[attr-defined]
                    )
                except Exception as exc:  # noqa: BLE001
                    logger.warning("search_research query seed extraction failed: %s", exc)
                    query_seed_entities = []
            seeds = list(query_seed_entities)
        if not seeds:
            if trace is not None:
                trace.fallback("no_temporal_seeds_for_project", project_id=candidate_project_id)
            continue
        any_seed_entities = True
        if trace is not None:
            trace.add_seed_entities(
                source="baseline_rows" if project_rows else "query_extraction",
                seeds=seeds,
                project_id=candidate_project_id,
            )

        try:
            temporal_scope_id = temporal_project_id(account_id, candidate_project_id)
            request_params = {
                "project_id": candidate_project_id,
                "temporal_project_id": temporal_scope_id,
                "seed_count": len(seeds),
                "as_of_us": parse_as_of_to_micros(as_of),
                "max_edges": max(candidate_limit * 2, candidate_limit),
            }
            if trace is not None:
                trace.branch("temporal_retrieve", **request_params)
            with trace.stage(f"web.temporal_retrieve.{candidate_project_id}") if trace is not None else _null_stage():
                temporal_payload = bridge.retrieve(
                    project_id=temporal_scope_id,
                    seed_entities=seeds,
                    as_of_us=request_params["as_of_us"],
                    max_edges=request_params["max_edges"],
                )
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "search_research failed during temporal retrieval for project %s: %s",
                candidate_project_id,
                exc,
            )
            temporal_errors.append((candidate_project_id, type(exc).__name__))
            if trace is not None:
                trace.error(exc, reason="temporal_retrieve_failed")
            continue

        temporal_results = temporal_payload.get("results") or []
        if trace is not None:
            trace.count(f"web.temporal_edges.{candidate_project_id}", len(temporal_results))
            trace.metadata.setdefault("temporal_payload_timings_ms", {})[
                candidate_project_id
            ] = temporal_payload.get("timingsMs") or {}
            trace.add_temporal_results(temporal_results, project_id=candidate_project_id)
        if not temporal_results:
            continue

        normalized_temporal_rows = _normalize_temporal_results(
            temporal_results,
            project_id=candidate_project_id,
        )
        if trace is not None:
            trace.add_candidates(
                f"web.normalized_temporal.{candidate_project_id}",
                normalized_temporal_rows,
            )
        candidate_rows.extend(normalized_temporal_rows)

    if not any_seed_entities:
        _raise_temporal_error(
            reason="no_temporal_seeds",
            message="Temporal research retrieval is required, but no temporal seed entities were available for the query.",
        )

    if not candidate_rows and temporal_errors:
        _raise_temporal_error(
            reason="temporal_retrieve_failed",
            message="Temporal research retrieval failed before a ranked result set could be produced.",
            error_type=temporal_errors[0][1],
        )

    if not candidate_rows:
        _raise_temporal_error(
            reason="empty_temporal_result",
            message="Temporal research retrieval completed but returned no temporal results for this query.",
        )

    notes.append(
        "Temporal graph enrichment supplied the rerank candidate set across "
        f"{len(candidate_project_ids)} project scope(s)."
    )

    reranked_rows, rerank_response = _apply_research_rerank(
        query,
        candidate_rows,
        limit=safe_limit,
        high_stakes=high_stakes,
        trace=trace,
    )
    annotated = _annotate_rows(
        reranked_rows,
        mode=mode,
        temporal_applied=temporal_applied,
        candidate_sources=["dense"] if not temporal_applied else ["temporal_graph"],
        rerank_response=rerank_response,
        notes=notes,
        project_scope=project_scope,
        candidate_project_ids=candidate_project_ids,
    )
    if trace is not None:
        trace.add_final_results(annotated)
    return annotated
