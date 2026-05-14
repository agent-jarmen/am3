"""Tests for account-based operator vs shared Neo4j routing."""

from am_server.neo4j_routing import (
    operator_account_ids,
    operator_neo4j_configured,
    use_operator_neo4j,
)


def test_operator_routing_off_by_default(monkeypatch):
    monkeypatch.delenv("AM_OPERATOR_ACCOUNT_IDS", raising=False)
    monkeypatch.delenv("NEO4J_OPERATOR_URI", raising=False)
    operator_account_ids.cache_clear()
    assert not operator_neo4j_configured()
    assert not use_operator_neo4j("any-account")


def test_operator_routing_matches_account(monkeypatch):
    monkeypatch.setenv("NEO4J_OPERATOR_URI", "bolt://127.0.0.1:7667")
    monkeypatch.setenv("AM_OPERATOR_ACCOUNT_IDS", "acct-alpha, acct-beta")
    operator_account_ids.cache_clear()
    assert operator_neo4j_configured()
    assert use_operator_neo4j("acct-alpha")
    assert use_operator_neo4j("acct-beta")
    assert not use_operator_neo4j("other")


def test_openclaw_graph_routing_uses_account_not_workspace(monkeypatch):
    """OpenClaw physical graph routing is account-based, not workspace-based."""

    from am_server import dependencies
    from agentic_memory.server import app as app_module

    monkeypatch.setenv("NEO4J_OPERATOR_URI", "bolt://127.0.0.1:7667")
    monkeypatch.setenv("AM_OPERATOR_ACCOUNT_IDS", "acct-alpha")
    operator_account_ids.cache_clear()
    monkeypatch.setattr(dependencies, "get_operator_graph", lambda: "operator-graph")
    monkeypatch.setattr(app_module, "get_graph_without_public_mcp_tenant", lambda: "public-graph")

    assert dependencies.graph_for_openclaw_workspace("acct-alpha") == "operator-graph"
    assert dependencies.graph_for_openclaw_workspace("ws-alpha") == "public-graph"
