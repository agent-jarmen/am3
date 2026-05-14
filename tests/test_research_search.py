"""Unit tests for research retrieval plus learned reranking."""

from __future__ import annotations

from unittest.mock import MagicMock, Mock

import pytest

from agentic_memory.server import research_search
from agentic_memory.server.reranking import RerankResponse, RerankScore
from agentic_memory.server.retrieval_trace import RetrievalTrace
from agentic_memory.server.temporal_contract import TemporalRetrievalRequiredError

pytestmark = [pytest.mark.unit]


def _make_pipeline(rows: list[dict[str, object]]) -> Mock:
    pipeline = Mock()
    pipeline._embedder = Mock()
    pipeline._embedder.embed.return_value = [0.1] * 768
    mock_run = Mock()
    mock_run.data.return_value = rows
    mock_session = Mock()
    mock_session.run.return_value = mock_run
    session_ctx = MagicMock()
    session_ctx.__enter__.return_value = mock_session
    session_ctx.__exit__.return_value = False
    pipeline._conn = Mock()
    pipeline._conn.session.return_value = session_ctx
    pipeline._extractor = Mock()
    pipeline._temporal_bridge = Mock()
    pipeline._temporal_bridge.is_available.return_value = False
    return pipeline


def test_search_research_applies_reranking_to_baseline_rows(monkeypatch):
    """Research search fans out temporal retrieval across inferred projects."""

    pipeline = _make_pipeline(
        [
            {
                "text": "Baseline alpha",
                "score": 0.91,
                "source_agent": "claude",
                "research_question": "Alpha?",
                "confidence": "high",
                "source_key": "deep_research_agent",
                "content_hash": "alpha",
                "project_id": "proj1",
                "entities": ["Alpha"],
                "node_labels": ["Memory", "Research", "Finding"],
            },
            {
                "text": "Baseline beta",
                "score": 0.82,
                "source_agent": "claude",
                "research_question": "Beta?",
                "confidence": "medium",
                "source_key": "deep_research_agent",
                "content_hash": "beta",
                "project_id": "proj2",
                "entities": ["Beta"],
                "node_labels": ["Memory", "Research", "Finding"],
            },
        ]
    )
    pipeline._temporal_bridge.is_available.return_value = True
    pipeline._temporal_bridge.retrieve.side_effect = [
        {
            "timingsMs": {"resolveSeeds": 1.0, "procedure": 2.0, "hydrate": 3.0, "total": 6.0},
            "results": [
                {
                    "confidence": 0.75,
                    "relevance": 1.0,
                    "retrievalScore": 0.66,
                    "subject": {"name": "Alpha"},
                    "predicate": "MENTIONS",
                    "object": {"name": "MCP"},
                    "evidence": [
                        {
                            "sourceKind": "research_finding",
                            "sourceId": "alpha",
                            "rawExcerpt": "Temporal alpha",
                        }
                    ],
                }
            ]
        },
        {
            "timingsMs": {"resolveSeeds": 1.5, "procedure": 2.5, "hydrate": 3.5, "total": 7.5},
            "results": [
                {
                    "confidence": 0.95,
                    "relevance": 1.0,
                    "retrievalScore": 0.88,
                    "subject": {"name": "Beta"},
                    "predicate": "MENTIONS",
                    "object": {"name": "Anthropic"},
                    "evidence": [
                        {
                            "sourceKind": "research_finding",
                            "sourceId": "beta",
                            "rawExcerpt": "Temporal beta",
                        }
                    ],
                }
            ]
        },
    ]

    monkeypatch.setattr(
        research_search,
        "rerank_documents",
        lambda query, documents, high_stakes=False: RerankResponse(
            applied=True,
            provider="cohere",
            model="rerank-v4.0-fast",
            scores=[
                RerankScore(index=1, relevance_score=0.96),
                RerankScore(index=0, relevance_score=0.25),
            ],
        ),
    )

    trace = RetrievalTrace(module="web", query="beta answer")
    rows = research_search.search_research(
        pipeline,
        query="beta answer",
        limit=2,
        as_of=None,
        trace=trace,
    )

    assert [row["text"] for row in rows] == ["Temporal beta", "Temporal alpha"]
    assert rows[0]["rerank_score"] == pytest.approx(0.96)
    assert rows[0]["retrieval_provenance"]["reranker_applied"] is True
    assert rows[0]["retrieval_provenance"]["mode"] == "temporal_graph"
    assert rows[0]["retrieval_provenance"]["project_scope"] == "inferred_project_fanout"
    assert {row["project_id"] for row in rows} == {"proj1", "proj2"}
    assert trace.candidate_counts["web.vector_baseline_raw"] == 2
    assert trace.candidate_counts["web.temporal_edges.proj2"] == 1
    assert trace.seed_entities
    assert trace.graph_temporal_results[0]["subject"] == "Alpha"
    assert trace.reranker_outputs[0]["rerank_score"] == pytest.approx(0.96)
    assert "web.rerank" in trace.timings_ms
    assert trace.final_results[0]["score_components"]["rerank_score"] == pytest.approx(0.96)


def test_search_research_explicit_project_id_filters_baseline_and_temporal(monkeypatch):
    """Explicit project_id remains a precision filter for research search."""

    pipeline = _make_pipeline(
        [
            {
                "text": "Only project one",
                "score": 0.91,
                "source_agent": "claude",
                "research_question": "Project one?",
                "confidence": "high",
                "source_key": "deep_research_agent",
                "content_hash": "alpha",
                "project_id": "proj1",
                "entities": ["Alpha"],
                "node_labels": ["Memory", "Research", "Finding"],
            }
        ]
    )
    pipeline._temporal_bridge.is_available.return_value = True
    pipeline._temporal_bridge.retrieve.return_value = {
        "results": [
            {
                "confidence": 0.9,
                "relevance": 1.0,
                "subject": {"name": "Alpha"},
                "predicate": "MENTIONS",
                "object": {"name": "MCP"},
                "evidence": [
                    {
                        "sourceKind": "research_finding",
                        "sourceId": "alpha",
                        "rawExcerpt": "Temporal alpha",
                    }
                ],
            }
        ]
    }
    monkeypatch.setattr(
        research_search,
        "rerank_documents",
        lambda query, documents, high_stakes=False: RerankResponse(applied=False),
    )

    rows = research_search.search_research(
        pipeline,
        query="alpha answer",
        limit=2,
        project_id="proj1",
        as_of=None,
    )

    session = pipeline._conn.session.return_value.__enter__.return_value
    assert session.run.call_args.kwargs["project_id"] == "proj1"
    assert pipeline._temporal_bridge.retrieve.call_args.kwargs["project_id"] == "proj1"
    assert rows[0]["project_id"] == "proj1"
    assert rows[0]["retrieval_provenance"]["project_scope"] == "explicit_project_id"


def test_search_research_trace_records_temporal_failure(monkeypatch):
    """Fail-closed research retrieval should still leave an inspectable trace."""

    pipeline = _make_pipeline(
        [
            {
                "text": "Baseline alpha",
                "score": 0.91,
                "source_agent": "claude",
                "research_question": "Alpha?",
                "confidence": "high",
                "source_key": "deep_research_agent",
                "content_hash": "alpha",
                "project_id": "proj1",
                "entities": ["Alpha"],
                "node_labels": ["Memory", "Research", "Finding"],
            }
        ]
    )
    pipeline._temporal_bridge.is_available.return_value = True
    pipeline._temporal_bridge.retrieve.side_effect = RuntimeError(
        "bridge down with token=super-secret-token"
    )
    monkeypatch.setattr(
        research_search,
        "rerank_documents",
        lambda query, documents, high_stakes=False: RerankResponse(applied=False),
    )

    trace = RetrievalTrace(module="web", query="alpha")
    with pytest.raises(TemporalRetrievalRequiredError):
        research_search.search_research(
            pipeline,
            query="alpha",
            limit=2,
            as_of=None,
            trace=trace,
        )

    assert trace.fallback_skip_reasons[-1]["reason"] == "temporal_retrieve_failed"
    assert trace.errors
    assert "super-secret-token" not in str(trace.to_dict())
    assert trace.final_results == []
