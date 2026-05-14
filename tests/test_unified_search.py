"""Unit tests for the unified cross-module search service."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from agentic_memory.server.result_types import UnifiedMemoryHit
from agentic_memory.server.retrieval_trace import RetrievalTrace
from agentic_memory.server.temporal_contract import TemporalRetrievalRequiredError
from agentic_memory.server.unified_search import search_all_memory_sync

pytestmark = [pytest.mark.unit]


def test_search_all_memory_merges_and_sorts_hits(monkeypatch):
    """Unified search merges hits and orders by normalized score."""
    monkeypatch.setattr(
        "agentic_memory.server.unified_search._normalize_code_results",
        lambda graph, query, limit: [
            UnifiedMemoryHit(
                module="code",
                source_kind="code_entity",
                source_id="sig:1",
                title="Code Hit",
                excerpt="code excerpt",
                score=0.51,
            )
        ],
    )
    monkeypatch.setattr(
        "agentic_memory.server.unified_search._search_research_structured",
        lambda pipeline, query, limit, as_of, account_id=None, project_id=None: [
            UnifiedMemoryHit(
                module="web",
                source_kind="research_finding",
                source_id="finding:1",
                title="Research Hit",
                excerpt="research excerpt",
                score=0.93,
                temporal_applied=True,
            )
        ],
    )
    monkeypatch.setattr(
        "agentic_memory.server.unified_search._search_conversation_structured",
        lambda pipeline, query, account_id, project_id, limit, as_of, temporal_required=False: [
            UnifiedMemoryHit(
                module="conversation",
                source_kind="conversation_turn",
                source_id="sess:0",
                title="Conversation Hit",
                excerpt="conversation excerpt",
                score=0.74,
            )
        ],
    )

    payload = search_all_memory_sync(
        query="neo4j",
        graph=MagicMock(),
        research_pipeline=MagicMock(),
        conversation_pipeline=MagicMock(),
    )

    assert [hit.module for hit in payload.results] == ["web", "conversation", "code"]
    assert payload.errors == []


def test_search_all_memory_records_partial_module_failures(monkeypatch):
    """One module failure does not suppress healthy module results."""
    monkeypatch.setattr(
        "agentic_memory.server.unified_search._normalize_code_results",
        lambda graph, query, limit: (_ for _ in ()).throw(RuntimeError("code down")),
    )
    monkeypatch.setattr(
        "agentic_memory.server.unified_search._search_research_structured",
        lambda pipeline, query, limit, as_of, account_id=None, project_id=None: [
            UnifiedMemoryHit(
                module="web",
                source_kind="research_finding",
                source_id="finding:1",
                title="Research Hit",
                excerpt="research excerpt",
                score=0.9,
            )
        ],
    )

    payload = search_all_memory_sync(
        query="neo4j",
        modules=["code", "web"],
        graph=MagicMock(),
        research_pipeline=MagicMock(),
        conversation_pipeline=None,
    )

    assert len(payload.results) == 1
    assert payload.results[0].module == "web"
    assert payload.errors == [{"module": "code", "message": "code down"}]


def test_search_all_memory_honors_module_filters(monkeypatch):
    """Requested modules limit which backends run."""
    code_called = False
    web_called = False
    conv_called = False

    def _code(*args, **kwargs):
        nonlocal code_called
        code_called = True
        return []

    def _web(*args, **kwargs):
        nonlocal web_called
        web_called = True
        return []

    def _conv(*args, **kwargs):
        nonlocal conv_called
        conv_called = True
        return []

    monkeypatch.setattr("agentic_memory.server.unified_search._normalize_code_results", _code)
    monkeypatch.setattr("agentic_memory.server.unified_search._search_research_structured", _web)
    monkeypatch.setattr("agentic_memory.server.unified_search._search_conversation_structured", _conv)

    search_all_memory_sync(
        query="neo4j",
        modules=["web", "conversation"],
        graph=MagicMock(),
        research_pipeline=MagicMock(),
        conversation_pipeline=MagicMock(),
    )

    assert code_called is False
    assert web_called is True
    assert conv_called is True


def test_search_all_memory_returns_temporal_partial_when_one_memory_module_succeeds(monkeypatch):
    """A good temporal research hit should not be hidden by empty conversation memory.

    Public hosted surfaces still require temporal retrieval, but unified search
    is a fan-out API. If research returns temporal-backed results and
    conversation has no temporal rows for the same project, the truthful product
    behavior is a partial success with an explicit warning rather than a total
    error.
    """

    monkeypatch.setattr(
        "agentic_memory.server.unified_search._search_research_structured",
        lambda pipeline, query, limit, as_of, account_id=None, project_id=None: [
            UnifiedMemoryHit(
                module="web",
                source_kind="research_finding",
                source_id="finding:anthropic",
                title="Anthropic connector approval",
                excerpt="OAuth, docs, evidence, and reviewer access are needed.",
                score=0.91,
                temporal_applied=True,
            )
        ],
    )

    def _conversation_failure(*args, **kwargs):
        raise TemporalRetrievalRequiredError(
            module="conversation",
            reason="empty_temporal_result",
            message="Temporal-first conversation retrieval completed but returned no usable results.",
        )

    monkeypatch.setattr(
        "agentic_memory.server.unified_search._search_conversation_structured",
        _conversation_failure,
    )

    payload = search_all_memory_sync(
        query="MCP connector approval",
        project_id="agentic-memory",
        modules=["web", "conversation"],
        research_pipeline=MagicMock(),
        conversation_pipeline=MagicMock(),
        fail_on_temporal_errors=True,
    )

    assert [hit.module for hit in payload.results] == ["web"]
    assert payload.results[0].temporal_applied is True
    assert payload.errors == [
        {
            "module": "conversation",
            "message": (
                "empty_temporal_result: Temporal-first conversation retrieval "
                "completed but returned no usable results."
            ),
        }
    ]


def test_search_all_memory_still_fails_when_all_temporal_memory_modules_fail(monkeypatch):
    """Temporal-first unified search still fails closed when nothing temporal works."""

    def _research_failure(*args, **kwargs):
        raise TemporalRetrievalRequiredError(
            module="web",
            reason="temporal_bridge_unavailable",
            message="Temporal research retrieval is required, but the temporal bridge is unavailable.",
        )

    def _conversation_failure(*args, **kwargs):
        raise TemporalRetrievalRequiredError(
            module="conversation",
            reason="empty_temporal_result",
            message="Temporal-first conversation retrieval completed but returned no usable results.",
        )

    monkeypatch.setattr(
        "agentic_memory.server.unified_search._search_research_structured",
        _research_failure,
    )
    monkeypatch.setattr(
        "agentic_memory.server.unified_search._search_conversation_structured",
        _conversation_failure,
    )

    with pytest.raises(TemporalRetrievalRequiredError) as exc_info:
        search_all_memory_sync(
            query="MCP connector approval",
            project_id="agentic-memory",
            modules=["web", "conversation"],
            research_pipeline=MagicMock(),
            conversation_pipeline=MagicMock(),
            fail_on_temporal_errors=True,
        )

    assert exc_info.value.module == "web"
    assert exc_info.value.reason == "temporal_bridge_unavailable"


def test_search_all_memory_preserves_submodule_trace_summaries(monkeypatch):
    """Unified traces should keep capped submodule summaries and merge ordering."""

    def _code(graph, query, limit, trace=None, **kwargs):
        if trace is not None:
            trace.count("code.semantic_candidates", 1)
            trace.add_final_results(
                [{"source_id": "code-1", "text": "x" * 2000, "score": 0.5}]
            )
        return [
            UnifiedMemoryHit(
                module="code",
                source_kind="code_entity",
                source_id="code-1",
                title="Code Hit",
                excerpt="code excerpt",
                score=0.5,
            )
        ]

    def _web(pipeline, query, limit, as_of, account_id=None, project_id=None, trace=None):
        if trace is not None:
            trace.count("web.temporal_edges.proj", 1)
            trace.add_final_results(
                [{"source_id": "web-1", "text": "web excerpt", "score": 0.9}]
            )
        return [
            UnifiedMemoryHit(
                module="web",
                source_kind="research_finding",
                source_id="web-1",
                title="Web Hit",
                excerpt="web excerpt",
                score=0.9,
                temporal_applied=True,
            )
        ]

    monkeypatch.setattr("agentic_memory.server.unified_search._normalize_code_results", _code)
    monkeypatch.setattr("agentic_memory.server.unified_search._search_research_structured", _web)

    trace = RetrievalTrace(module="unified", query="memory trace")
    payload = search_all_memory_sync(
        query="memory trace",
        modules=["code", "web"],
        graph=MagicMock(),
        research_pipeline=MagicMock(),
        trace=trace,
    )

    assert [hit.module for hit in payload.results] == ["web", "code"]
    assert [subtrace["module"] for subtrace in trace.submodule_traces] == ["code", "web"]
    assert trace.final_results[0]["id"] == "web-1"
    assert "[truncated]" in str(trace.to_dict())
