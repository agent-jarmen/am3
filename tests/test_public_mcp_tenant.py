"""Public MCP tenant-boundary regression tests.

These tests exercise the tool-layer hardening without needing a live MCP
transport. The public MCP wrappers are called directly with the same
``AuthContext`` that ``am-server`` middleware binds during a real request.
"""

from __future__ import annotations

import asyncio
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import Mock

from am_server.auth import AuthContext, reset_current_auth_context, set_current_auth_context


@contextmanager
def public_context(account_id: str, workspace_id: str = "ws_demo"):
    """Temporarily bind a public MCP account auth context for one test."""

    token = set_current_auth_context(
        AuthContext(
            auth_type="oauth",
            raw_token="test-token",
            account_id=account_id,
            workspace_id=workspace_id,
        )
    )
    try:
        yield
    finally:
        reset_current_auth_context(token)


def test_public_search_web_memory_preserves_in_account_project_id(monkeypatch):
    """Caller project ids are optional in-account filters, not tenant ids."""

    from agentic_memory.server import app as app_module
    from agentic_memory.server import public_mcp

    captured = {}

    async def fake_search_web_memory(**kwargs):
        captured.update(kwargs)
        return "ok"

    monkeypatch.setattr(app_module, "search_web_memory", fake_search_web_memory)

    with public_context("acct_demo"):
        result = asyncio.run(
            public_mcp.search_web_memory(query="private term", project_id="default")
        )

    assert result == "ok"
    assert captured["project_id"] == "default"


def test_public_search_all_memory_does_not_default_project_to_account(monkeypatch):
    """Broad public memory search leaves project_id unset and relies on account filtering."""

    from agentic_memory.server import app as app_module
    from agentic_memory.server import public_mcp

    captured = {}

    async def fake_search_all_memory(**kwargs):
        captured.update(kwargs)
        return "ok"

    monkeypatch.setattr(app_module, "search_all_memory", fake_search_all_memory)
    monkeypatch.setattr(public_mcp, "graph_for_public_mcp_account", lambda: object())

    with public_context("acct_demo"):
        result = asyncio.run(
            public_mcp.search_all_memory(
                query="launch notes",
                modules="web,conversation",
            )
        )

    assert result == "ok"
    assert captured["project_id"] is None
    assert captured["repo_id"] is None
    assert captured["modules"] == "web,conversation"


def test_internal_public_context_passes_account_to_unified_search(monkeypatch):
    """Internal handlers pass account_id separately from optional project_id."""

    from agentic_memory.server import app as app_module

    captured = {}

    class FakeResponse:
        def to_dict(self):
            return {"results": [], "errors": []}

    def fake_search_all_memory_sync(**kwargs):
        captured.update(kwargs)
        return FakeResponse()

    monkeypatch.setattr(app_module, "get_graph", lambda: None)
    monkeypatch.setattr(app_module, "_get_research_pipeline", lambda: None)
    monkeypatch.setattr(app_module, "_get_mcp_conversation_pipeline", lambda: None)
    monkeypatch.setattr(app_module, "search_all_memory_sync", fake_search_all_memory_sync)

    with public_context("acct_demo"):
        result = asyncio.run(
            app_module.search_all_memory(
                query="same project id",
                project_id="default",
                modules="web",
            )
        )

    assert "No relevant memory found." in result
    assert captured["account_id"] == "acct_demo"
    assert captured["project_id"] == "default"


def test_public_search_codebase_requires_workspace_repo_binding(monkeypatch):
    """Public code search returns no graph data when the account has no repo binding."""

    from agentic_memory.server import app as app_module
    from agentic_memory.server import public_mcp

    async def unexpected_search_codebase(**kwargs):  # pragma: no cover - proves no delegation
        raise AssertionError(f"unexpected delegation: {kwargs}")

    monkeypatch.setattr(app_module, "search_codebase", unexpected_search_codebase)
    monkeypatch.setattr(public_mcp, "graph_for_public_mcp_account", lambda: object())
    monkeypatch.setattr(public_mcp, "public_mcp_repo_id", Mock(side_effect=public_mcp.PublicMcpTenantError(
        code="public_mcp_repo_scope_unbound",
        message="No code repositories are bound to the authenticated account.",
    )))

    with public_context("acct_demo"):
        result = asyncio.run(public_mcp.search_codebase(query="auth middleware"))

    assert "public_mcp_repo_scope_unbound" in result


def test_public_list_project_and_repo_ids_is_account_filtered(monkeypatch, tmp_path):
    """The discovery tool lists only ids visible inside the authenticated account."""

    from agentic_memory.product.state import ProductStateStore
    from am_server import dependencies
    from am_server import public_mcp_tenant
    from agentic_memory.server import repo_identity

    monkeypatch.setenv("CODEMEMORY_PRODUCT_STATE", str(tmp_path / "product-state.json"))
    dependencies.get_product_store.cache_clear()
    store = ProductStateStore(tmp_path / "product-state.json")
    store.upsert_repo(
        str(tmp_path / "demo"),
        label="Demo",
        metadata={"account_id": "acct_demo", "workspace_id": "ws_demo", "repo_id": "jarmen423/demo"},
    )
    store.upsert_repo(
        str(tmp_path / "private"),
        label="Private",
        metadata={"account_id": "acct_private", "workspace_id": "ws_private", "repo_id": "jarmen423/private"},
    )

    def fake_resolve_repo_id(graph, requested_repo_id):
        return SimpleNamespace(
            repo_resolution_status="resolved",
            resolved_repo_id=requested_repo_id,
            stored_repo_id=f"stored:{requested_repo_id}",
        )

    monkeypatch.setattr(repo_identity, "resolve_repo_id", fake_resolve_repo_id)

    class FakeSession:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def run(self, *_args, **kwargs):
            assert kwargs["account_id"] == "acct_demo"
            return [{"project_id": "default"}]

    graph = SimpleNamespace(driver=SimpleNamespace(session=lambda: FakeSession()))

    with public_context("acct_demo"):
        payload = public_mcp_tenant.public_mcp_project_and_repo_ids(graph)

    assert payload == {
        "status": "ok",
        "account_id": "acct_demo",
        "project_ids": ["default"],
        "repo_ids": ["jarmen423/demo"],
    }


def test_public_account_uses_operator_graph_only_when_allowlisted(monkeypatch):
    """Personal/operator accounts route to the private graph only when allowlisted."""

    from am_server import dependencies
    from am_server.neo4j_routing import operator_account_ids
    from am_server.public_mcp_tenant import graph_for_public_mcp_account
    from agentic_memory.server import app as app_module

    monkeypatch.setenv("NEO4J_OPERATOR_URI", "bolt://127.0.0.1:7667")
    monkeypatch.setenv("AM_OPERATOR_ACCOUNT_IDS", "acct_personal")
    operator_account_ids.cache_clear()
    monkeypatch.setattr(dependencies, "get_operator_graph", lambda: "operator-graph")
    monkeypatch.setattr(app_module, "get_graph_without_public_mcp_tenant", lambda: "public-graph")

    with public_context("acct_personal", workspace_id="ws_personal"):
        assert graph_for_public_mcp_account() == "operator-graph"
    with public_context("acct_demo"):
        assert graph_for_public_mcp_account() == "public-graph"
