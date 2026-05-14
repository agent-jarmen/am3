"""Unit tests for conversation retrieval plus learned reranking."""

from __future__ import annotations

from unittest.mock import Mock

import pytest

from agentic_memory.server import tools
from agentic_memory.server.reranking import RerankResponse, RerankScore
from agentic_memory.server.retrieval_trace import RetrievalTrace

pytestmark = [pytest.mark.unit]


def test_search_conversation_turns_sync_applies_reranking(monkeypatch):
    pipeline = Mock()
    pipeline._conn = Mock()
    pipeline._embedder = Mock()
    pipeline._extractor = Mock()
    pipeline._temporal_bridge = Mock()
    pipeline._temporal_bridge.is_available.return_value = False

    monkeypatch.setattr(
        tools,
        "_vector_conversation_search",
        lambda *args, **kwargs: [
            {
                "session_id": "s1",
                "turn_index": 0,
                "role": "assistant",
                "content": "baseline alpha",
                "source_agent": "claude",
                "timestamp": "2026-03-01T00:00:00+00:00",
                "ingested_at": "2026-03-01T00:00:00+00:00",
                "entities": ["alpha"],
                "score": 0.91,
            },
            {
                "session_id": "s1",
                "turn_index": 1,
                "role": "assistant",
                "content": "baseline beta",
                "source_agent": "claude",
                "timestamp": "2026-03-01T00:01:00+00:00",
                "ingested_at": "2026-03-01T00:01:00+00:00",
                "entities": ["beta"],
                "score": 0.73,
            },
        ],
    )
    monkeypatch.setattr(
        tools,
        "rerank_documents",
        lambda query, documents, high_stakes=False: RerankResponse(
            applied=True,
            provider="cohere",
            model="rerank-v4.0-fast",
            scores=[
                RerankScore(index=1, relevance_score=0.98),
                RerankScore(index=0, relevance_score=0.11),
            ],
        ),
    )

    rows = tools.search_conversation_turns_sync(
        pipeline,
        query="beta turn",
        project_id=None,
        role=None,
        limit=2,
        as_of=None,
        log_prefix="test.conversation",
    )

    assert [row["content"] for row in rows] == ["baseline beta", "baseline alpha"]
    assert rows[0]["rerank_score"] == pytest.approx(0.98)
    assert rows[0]["retrieval_provenance"]["reranker_applied"] is True
    assert rows[0]["retrieval_provenance"]["mode"] == "dense_only"


def test_search_conversation_turns_sync_infers_project_fanout(monkeypatch):
    """Broad temporal conversation search fans out across inferred projects."""

    pipeline = Mock()
    pipeline._conn = Mock()
    pipeline._embedder = Mock()
    pipeline._extractor = Mock()
    pipeline._temporal_bridge = Mock()
    pipeline._temporal_bridge.is_available.return_value = True
    pipeline._temporal_bridge.retrieve.side_effect = [
        {
            "timingsMs": {"resolveSeeds": 1.0, "procedure": 2.0, "hydrate": 1.0, "total": 4.0},
            "results": [
                {
                    "confidence": 0.9,
                    "relevance": 1.0,
                    "retrievalScore": 0.91,
                    "evidence": [
                        {"sourceKind": "conversation_turn", "sourceId": "s1:0"},
                    ],
                }
            ]
        },
        {
            "timingsMs": {"resolveSeeds": 1.0, "procedure": 2.0, "hydrate": 1.0, "total": 4.0},
            "results": [
                {
                    "confidence": 0.8,
                    "relevance": 1.0,
                    "retrievalScore": 0.81,
                    "evidence": [
                        {"sourceKind": "conversation_turn", "sourceId": "s2:0"},
                    ],
                }
            ]
        },
    ]

    monkeypatch.setattr(
        tools,
        "_vector_conversation_search",
        lambda *args, **kwargs: [
            {
                "session_id": "s1",
                "turn_index": 0,
                "role": "assistant",
                "content": "project one memory",
                "project_id": "project-one",
                "entities": ["MCP"],
                "score": 0.95,
            },
            {
                "session_id": "s2",
                "turn_index": 0,
                "role": "assistant",
                "content": "project two memory",
                "project_id": "project-two",
                "entities": ["Anthropic"],
                "score": 0.85,
            },
        ],
    )
    monkeypatch.setattr(tools, "collect_seed_entities", lambda rows, limit=5: ["MCP"])
    monkeypatch.setattr(
        tools,
        "_fetch_conversation_turn",
        lambda conn, session_id, turn_index, project_id=None: {
            "session_id": session_id,
            "turn_index": turn_index,
            "role": "assistant",
            "content": f"{project_id} hydrated",
            "project_id": project_id,
            "entities": [],
        },
    )
    monkeypatch.setattr(
        tools,
        "rerank_documents",
        lambda query, documents, high_stakes=False: RerankResponse(applied=False),
    )

    trace = RetrievalTrace(module="conversation", query="MCP approval")
    rows = tools.search_conversation_turns_sync(
        pipeline,
        query="MCP approval",
        project_id=None,
        role=None,
        limit=5,
        as_of=None,
        log_prefix="test.conversation",
        temporal_required=True,
        trace=trace,
    )

    retrieved_projects = [
        call.kwargs["project_id"] for call in pipeline._temporal_bridge.retrieve.call_args_list
    ]
    assert retrieved_projects == ["project-one", "project-two"]
    assert {row["project_id"] for row in rows} == {"project-one", "project-two"}
    assert rows[0]["retrieval_provenance"]["project_scope"] == "inferred_project_fanout"
    assert rows[0]["retrieval_provenance"]["candidate_project_ids"] == [
        "project-one",
        "project-two",
    ]
    assert rows[0]["retrieval_provenance"]["candidate_sources"] == ["temporal_graph"]
    assert trace.candidate_counts["conversation.vector_baseline_raw"] == 2
    assert trace.candidate_counts["conversation.temporal_edges.project-one"] == 1
    assert trace.seed_entities
    assert trace.graph_temporal_results[0]["source_kind"] == "conversation_turn"
    assert trace.reranker_inputs
    assert trace.final_results[0]["score_components"]["temporal_score"] == pytest.approx(0.91)
