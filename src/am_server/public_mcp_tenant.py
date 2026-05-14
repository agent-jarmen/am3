"""Tenant boundary helpers for hosted public MCP tool execution.

Public MCP requests enter the system through the ``am-server`` FastAPI
middleware, but the actual tools run inside a mounted FastMCP app. This module
bridges those layers: it reads the middleware-bound auth context, derives the
authenticated account, chooses the correct Neo4j graph/pipelines for that
account, and applies account-level filters independently from user-facing
``project_id`` values.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

from am_server.auth import AuthContext, current_auth_context


@dataclass(frozen=True)
class PublicMcpTenantError(Exception):
    """Tool-facing public MCP tenant error.

    Attributes:
        code: Stable machine-readable code used in tool responses and tests.
        message: Human-readable explanation safe to return to the MCP caller.
    """

    code: str
    message: str

    def __str__(self) -> str:
        """Return the user-facing message when raised or formatted."""

        return self.message


def tenant_error_text(exc: PublicMcpTenantError) -> str:
    """Format a tenant failure for string-returning MCP tools."""

    return f"Error: {exc.code}: {exc.message}"


def tenant_error_payload(exc: PublicMcpTenantError) -> dict[str, str]:
    """Format a tenant failure for dict-returning MCP tools."""

    return {"status": "error", "code": exc.code, "message": exc.message}


def public_mcp_auth_context(required: bool = False) -> AuthContext | None:
    """Return the auth context for the current public MCP request.

    Args:
        required: When ``True``, raise a tenant error if no context is bound.

    Returns:
        The current :class:`~am_server.auth.AuthContext`, or ``None`` outside a
        public MCP HTTP request.
    """

    context = current_auth_context()
    if context is None and required:
        raise PublicMcpTenantError(
            code="public_mcp_auth_context_missing",
            message="Public MCP tools require an authenticated account context.",
        )
    return context


def public_mcp_account_id(required: bool = False) -> str | None:
    """Return the account id that bounds the current public MCP request.

    ``account_id`` is the tenant boundary for hosted public MCP. It is separate
    from ``project_id`` and ``workspace_id``; neither may substitute for it.
    """

    context = public_mcp_auth_context(required=required)
    account_id = str(getattr(context, "account_id", "") or "").strip() if context else ""
    if not account_id and required:
        raise PublicMcpTenantError(
            code="public_mcp_account_required",
            message="Public MCP tools require an auth token bound to exactly one account_id.",
        )
    return account_id or None


def public_mcp_project_id(project_id: str | None) -> str | None:
    """Normalize an optional in-account public MCP project scope.

    ``project_id`` is not a tenant boundary. It is an optional application-level
    namespace inside the authenticated account.
    """

    requested = str(project_id or "").strip()
    return requested or None


def graph_for_public_mcp_account():
    """Return the code graph routed for the authenticated public MCP account."""

    from am_server.dependencies import get_operator_graph
    from agentic_memory.server.app import get_graph_without_public_mcp_tenant

    account_id = public_mcp_account_id(required=True)
    if account_id in _operator_account_ids():
        return get_operator_graph()
    return get_graph_without_public_mcp_tenant()


def pipelines_for_public_mcp_account():
    """Return research and conversation pipelines routed for the public account."""

    from am_server.dependencies import (
        get_conversation_pipeline,
        get_operator_conversation_pipeline,
        get_operator_pipeline,
        get_pipeline,
    )

    account_id = public_mcp_account_id(required=True)
    if account_id in _operator_account_ids():
        return get_operator_pipeline(), get_operator_conversation_pipeline()
    return get_pipeline(), get_conversation_pipeline()


def research_pipeline_for_public_mcp_account():
    """Return the research pipeline routed for the public account."""

    return pipelines_for_public_mcp_account()[0]


def conversation_pipeline_for_public_mcp_account():
    """Return the conversation pipeline routed for the public account."""

    return pipelines_for_public_mcp_account()[1]


def _repo_binding_candidates(record: dict[str, Any]) -> list[str]:
    """Extract possible graph repo ids from one product-state repo record."""

    metadata = record.get("metadata") if isinstance(record.get("metadata"), dict) else {}
    explicit_candidates: list[Any] = [
        metadata.get("repo_id"),
        metadata.get("canonical_repo_id"),
        metadata.get("stored_repo_id"),
        metadata.get("root_path"),
    ]
    for key in ("repo_ids", "repo_aliases"):
        values = metadata.get(key)
        if isinstance(values, list):
            explicit_candidates.extend(values)

    # Prefer explicit repo identity metadata. Fall back to path/label only for
    # older product-state records that predate hosted workspace repo metadata.
    raw_candidates = explicit_candidates
    if not any(str(value or "").strip() for value in explicit_candidates):
        raw_candidates = [record.get("path"), record.get("label")]

    candidates: list[str] = []
    for value in raw_candidates:
        text = str(value or "").strip()
        if text and text not in candidates:
            candidates.append(text)
    return candidates


def visible_repo_ids_for_public_workspace(graph: Any) -> list[str]:
    """Return outward-facing repo ids explicitly bound to this public account.

    Repo bindings are stored in product state because code graph nodes do not
    necessarily carry hosted account ownership. A record is visible only when
    its ``metadata.account_id`` equals the authenticated account.
    """

    from am_server.dependencies import get_product_store
    from agentic_memory.server.repo_identity import resolve_repo_id

    account_id = public_mcp_account_id(required=True)
    visible: set[str] = set()
    state = get_product_store().load()
    for record in state.get("repos", []):
        metadata = record.get("metadata") if isinstance(record.get("metadata"), dict) else {}
        if str(metadata.get("account_id") or "").strip() != account_id:
            continue
        for candidate in _repo_binding_candidates(record):
            resolution = resolve_repo_id(graph, candidate)
            if resolution.repo_resolution_status != "unknown_repo_id" and resolution.resolved_repo_id:
                visible.add(resolution.resolved_repo_id)
    return sorted(visible)


def public_mcp_repo_id(graph: Any, repo_id: str | None) -> str | None:
    """Resolve a public MCP repo scope without allowing global graph fallback.

    Args:
        graph: Routed graph for the authenticated account.
        repo_id: Caller-supplied outward or legacy repo id, if any.

    Returns:
        Stored graph ``repo_id`` suitable for lower-level code search.

    Raises:
        PublicMcpTenantError: If no explicit binding exists, multiple bindings
        require the caller to choose one, or the requested repo is not visible.
    """

    from agentic_memory.server.repo_identity import resolve_repo_id

    visible = visible_repo_ids_for_public_workspace(graph)
    requested = str(repo_id or "").strip()
    if not visible:
        raise PublicMcpTenantError(
            code="public_mcp_repo_scope_unbound",
            message="No code repositories are bound to the authenticated account.",
        )
    if not requested:
        if len(visible) == 1:
            requested = visible[0]
        else:
            raise PublicMcpTenantError(
                code="public_mcp_repo_id_required",
                message=(
                    "Multiple repositories are bound to this account; pass an "
                    "explicit repo_id from list_project_and_repo_ids."
                ),
            )

    resolution = resolve_repo_id(graph, requested)
    if resolution.repo_resolution_status == "unknown_repo_id" or not resolution.resolved_repo_id:
        raise PublicMcpTenantError(
            code="public_mcp_repo_scope_denied",
            message=f"Repo `{requested}` is not visible to the authenticated account.",
        )
    if resolution.resolved_repo_id not in set(visible):
        raise PublicMcpTenantError(
            code="public_mcp_repo_scope_denied",
            message=f"Repo `{resolution.resolved_repo_id}` is not visible to the authenticated account.",
        )
    return resolution.stored_repo_id


def public_mcp_project_and_repo_ids(graph: Any) -> dict[str, Any]:
    """Return only ids visible inside the current public MCP account."""

    return {
        "status": "ok",
        "account_id": public_mcp_account_id(required=True),
        "project_ids": visible_project_ids_for_public_account(graph),
        "repo_ids": visible_repo_ids_for_public_workspace(graph),
    }


# Backwards-compatible aliases for callers patched before the account-boundary
# naming was made explicit. New public MCP code should import the account names.
graph_for_public_mcp_workspace = graph_for_public_mcp_account
pipelines_for_public_mcp_workspace = pipelines_for_public_mcp_account
research_pipeline_for_public_mcp_workspace = research_pipeline_for_public_mcp_account
conversation_pipeline_for_public_mcp_workspace = conversation_pipeline_for_public_mcp_account


def visible_project_ids_for_public_account(graph: Any) -> list[str]:
    """Return project ids stamped on memory belonging to the public account."""

    account_id = public_mcp_account_id(required=True)
    try:
        with graph.driver.session() as session:
            rows = session.run(
                """
                MATCH (n)
                WHERE n.account_id = $account_id AND n.project_id IS NOT NULL
                RETURN DISTINCT n.project_id AS project_id
                ORDER BY project_id
                """,
                account_id=account_id,
            )
            return [str(row["project_id"]) for row in rows if row.get("project_id")]
    except Exception:
        return []


def _operator_account_ids() -> frozenset[str]:
    """Return account ids that should route to the private/operator graph."""

    from am_server.neo4j_routing import operator_account_ids

    return operator_account_ids()


def tenant_routing_status() -> dict[str, Any]:
    """Summarize whether hosted public MCP tenant routing is configured.

    Publication readiness should not go green when the public process default
    graph still points at the private/operator database. The expected hosted
    shape is a shared public ``NEO4J_URI`` plus a distinct
    ``NEO4J_OPERATOR_URI`` used only for account ids in
    ``AM_OPERATOR_ACCOUNT_IDS``.
    """

    default_uri = os.environ.get("NEO4J_URI", "").strip()
    operator_uri = os.environ.get("NEO4J_OPERATOR_URI", "").strip()
    operator_ids = sorted(_operator_account_ids())
    ready = bool(default_uri and operator_uri and operator_ids and default_uri != operator_uri)
    return {
        "ready": ready,
        "default_neo4j_uri_configured": bool(default_uri),
        "operator_neo4j_uri_configured": bool(operator_uri),
        "operator_account_count": len(operator_ids),
        "default_and_operator_distinct": bool(default_uri and operator_uri and default_uri != operator_uri),
    }
