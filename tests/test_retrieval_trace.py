"""Unit tests for retrieval trace sanitization and structure."""

from __future__ import annotations

from agentic_memory.server.retrieval_trace import RetrievalTrace, sanitize_trace_value


def test_retrieval_trace_redacts_secrets_and_clips_large_text():
    """Trace output should be safe for internal diagnostics and future UI use."""

    trace = RetrievalTrace(module="web", query="explain retrieval")
    trace.metadata["provider_payload"] = {
        "api_key": "sk-this-value-should-not-appear",
        "authorization": "Bearer super-secret-token",
        "prompt": "x" * 1000,
    }
    trace.add_candidates(
        "large_branch",
        [{"source_id": "doc-1", "text": "alpha " * 200, "score": 0.9}],
    )

    payload = trace.to_dict()
    rendered = str(payload)
    assert "sk-this-value" not in rendered
    assert "Bearer super-secret-token" not in rendered
    assert "[redacted]" in rendered
    assert "[truncated]" in rendered


def test_sanitize_trace_value_caps_lists():
    """Large raw arrays should be represented with a truncation marker."""

    sanitized = sanitize_trace_value(list(range(40)))

    assert len(sanitized) == 31
    assert sanitized[-1] == {"truncated_count": 10}
