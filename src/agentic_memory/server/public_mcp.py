"""Public, review-friendly FastMCP app that reuses internal tool implementations.

This module defines ``public_mcp``, a :class:`mcp.server.fastmcp.FastMCP` instance
intended for **plugin marketplaces, hosted bridges, or other external clients**
that should see a smaller, annotated tool surface than the full developer
server in ``agentic_memory.server.app``.

Integration pattern:
    Each tool function uses a **lazy import** of ``agentic_memory.server.app as
    internal_app`` inside the function body. That defers importing the heavy
    application module until a tool is invoked, which reduces the risk of import
    cycles during package initialization and matches how optional surfaces are
    loaded.

    The tool **names** and **annotations** are the public contract:
    ``@_public_tool("...")`` registers an explicit MCP name and attaches
    ``ToolAnnotations`` from :func:`am_server.mcp_profiles.public_tool_annotations`.
    The **behavior** is delegated to the matching handler on ``internal_app`` so
    there is a single implementation path for Neo4j, embeddings, and policies.

Conversation tools:
    :func:`agentic_memory.server.tools.register_conversation_tools` is called
    with ``annotation_resolver=public_tool_annotations`` so conversation search,
    context retrieval, and ``add_message`` share the same annotation policy as
    code-facing tools.

Error behavior:
    Return values are whatever the internal app returns (typically Markdown or
    JSON strings). Exceptions are handled inside ``internal_app`` handlers;
    this module does not add a second error layer.
"""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from am_server.mcp_profiles import public_tool_annotations
from am_server.public_mcp_tenant import (
    PublicMcpTenantError,
    graph_for_public_mcp_account,
    public_mcp_account_id,
    public_mcp_project_and_repo_ids,
    public_mcp_project_id,
    public_mcp_repo_id,
    tenant_error_text,
)
from agentic_memory.server.tools import register_conversation_tools

public_mcp = FastMCP("Agentic Memory Public")


def _public_tool(name: str):
    """Decorate a function as a named public MCP tool with shared annotations.

    Wraps :meth:`FastMCP.tool` so each exported tool uses a **stable MCP name**
    (the ``name`` argument) independent of the Python function identifier, and
    receives frozen ``ToolAnnotations`` for safety/read-only hints to clients.

    Args:
        name: Public tool identifier exposed over MCP.

    Returns:
        A decorator that registers the wrapped callable on ``public_mcp``.
    """

    return public_mcp.tool(name=name, annotations=public_tool_annotations(name))


@_public_tool("search_codebase")
async def search_codebase(
    query: str,
    limit: int = 5,
    domain: str = "code",
    repo_id: str | None = None,
    retrieval_policy: str = "safe",
) -> str:
    """Search indexed code for snippets and symbols relevant to ``query``.

    Delegates to ``internal_app.search_codebase`` (hybrid retrieval, domain and
    policy aware). See that handler for full semantics and error strings.

    Args:
        query: Natural-language or keyword code search string.
        limit: Maximum hits to return.
        domain: Search domain forwarded to the internal implementation.
        repo_id: Optional repository scope.
        retrieval_policy: Retrieval policy (e.g. ``safe``); forwarded unchanged.

    Returns:
        Formatted result string from the internal MCP implementation.
    """
    from agentic_memory.server import app as internal_app

    try:
        scoped_repo_id = public_mcp_repo_id(graph_for_public_mcp_account(), repo_id)
    except PublicMcpTenantError as exc:
        return tenant_error_text(exc)

    return await internal_app.search_codebase(
        query=query,
        limit=limit,
        domain=domain,
        repo_id=scoped_repo_id,
        retrieval_policy=retrieval_policy,
    )


@_public_tool("get_file_dependencies")
async def get_file_dependencies(file_path: str, repo_id: str | None = None) -> str:
    """Describe import relationships for ``file_path`` in the code graph.

    Args:
        file_path: Repository-relative path to analyze.
        repo_id: Optional repo scope for multi-repo graphs.

    Returns:
        Markdown or error text from ``internal_app.get_file_dependencies``.
    """
    from agentic_memory.server import app as internal_app

    try:
        scoped_repo_id = public_mcp_repo_id(graph_for_public_mcp_account(), repo_id)
    except PublicMcpTenantError as exc:
        return tenant_error_text(exc)

    return await internal_app.get_file_dependencies(file_path=file_path, repo_id=scoped_repo_id)


@_public_tool("trace_execution_path")
async def trace_execution_path(
    start_symbol: str,
    max_depth: int = 2,
    force_refresh: bool = False,
    repo_id: str | None = None,
) -> str:
    """Explore likely call/import neighborhoods around ``start_symbol``.

    Args:
        start_symbol: Seed symbol or identifier as accepted by the internal tool.
        max_depth: Graph traversal depth cap.
        force_refresh: When ``True``, bypass any cached path materialization.
        repo_id: Optional repository scope.

    Returns:
        Trace report string from ``internal_app.trace_execution_path``.
    """
    from agentic_memory.server import app as internal_app

    try:
        scoped_repo_id = public_mcp_repo_id(graph_for_public_mcp_account(), repo_id)
    except PublicMcpTenantError as exc:
        return tenant_error_text(exc)

    return await internal_app.trace_execution_path(
        start_symbol=start_symbol,
        max_depth=max_depth,
        force_refresh=force_refresh,
        repo_id=scoped_repo_id,
    )


@_public_tool("search_all_memory")
async def search_all_memory(
    query: str,
    limit: int = 10,
    project_id: str | None = None,
    repo_id: str | None = None,
    as_of: str | None = None,
    modules: str | None = None,
) -> str:
    """Run the broad default search across all memory domains.

    Use this first for prompts like "what do I know", "what did I research",
    or "what did we decide". Omit ``project_id`` for broad authorized-scope
    recall; pass it only when deliberately drilling into one project.

    Args:
        query: User or agent query spanning multiple memory kinds.
        limit: Global or per-module limit depending on internal handler rules.
        project_id: Optional precision filter for project-aware memory.
        repo_id: Code graph repository scope.
        as_of: Optional temporal cutoff for time-bounded memory.
        modules: Optional comma-separated or structured module filter string.

    Returns:
        Combined result string from ``internal_app.search_all_memory``.
    """
    from agentic_memory.server import app as internal_app

    try:
        scoped_project_id = public_mcp_project_id(project_id)
        public_mcp_account_id(required=True)
        graph = graph_for_public_mcp_account()
        requested_modules = [part.strip() for part in modules.split(",") if part.strip()] if modules else None
        code_requested = requested_modules is None or "code" in requested_modules
        scoped_repo_id = repo_id
        scoped_modules = requested_modules
        if code_requested:
            try:
                scoped_repo_id = public_mcp_repo_id(graph, repo_id)
            except PublicMcpTenantError as exc:
                # Broad public search still works for account-owned research
                # and conversation memory. Code search is removed unless the
                # caller explicitly asked for code or supplied a forbidden repo.
                if repo_id or requested_modules == ["code"]:
                    return tenant_error_text(exc)
                scoped_modules = [item for item in (requested_modules or ["web", "conversation"]) if item != "code"]
        scoped_modules_text = ",".join(scoped_modules) if scoped_modules else modules
    except PublicMcpTenantError as exc:
        return tenant_error_text(exc)

    return await internal_app.search_all_memory(
        query=query,
        limit=limit,
        project_id=scoped_project_id,
        repo_id=scoped_repo_id,
        as_of=as_of,
        modules=scoped_modules_text,
    )


@_public_tool("list_project_and_repo_ids")
def list_project_and_repo_ids_tool() -> dict:
    """List the currently known project ids and outward-facing repo ids."""

    try:
        return public_mcp_project_and_repo_ids(graph_for_public_mcp_account())
    except PublicMcpTenantError as exc:
        return {"status": "error", "code": exc.code, "message": exc.message}


@_public_tool("search_web_memory")
async def search_web_memory(
    query: str,
    limit: int = 5,
    project_id: str | None = None,
    as_of: str | None = None,
) -> str:
    """Search saved research/web findings only.

    This is a drill-down tool for research artifacts created by
    ``memory_ingest_research``. Use ``search_all_memory`` first for broad memory
    questions that might involve research, conversations, or code.

    Args:
        query: Research question or keywords.
        limit: Maximum number of web-memory hits.
        project_id: Optional precision filter for one project.
        as_of: Optional ingested-at ceiling for historical queries.

    Returns:
        Result string from ``internal_app.search_web_memory``.
    """
    from agentic_memory.server import app as internal_app

    try:
        scoped_project_id = public_mcp_project_id(project_id)
        public_mcp_account_id(required=True)
    except PublicMcpTenantError as exc:
        return tenant_error_text(exc)

    return await internal_app.search_web_memory(
        query=query,
        limit=limit,
        project_id=scoped_project_id,
        as_of=as_of,
    )


@_public_tool("memory_ingest_research")
async def memory_ingest_research(
    type: str,
    content: str,
    project_id: str,
    session_id: str,
    source_agent: str,
    title: str | None = None,
    research_question: str | None = None,
    confidence: str | None = None,
    findings: list | None = None,
    citations: list | None = None,
) -> str:
    """Persist structured research content into the memory graph.

    The parameter ``type`` (Python name) carries the document or ingest kind
    expected by the internal pipeline; it shadows the builtin ``type`` name
    intentionally to match the MCP tool schema.

    Args:
        type: Research record type / category string.
        content: Main body text or serialized findings.
        project_id: Project namespace for the research record.
        session_id: Logical session or run identifier.
        source_agent: Agent or integration name for provenance.
        title: Optional display title.
        research_question: Optional originating question.
        confidence: Optional qualitative or encoded confidence label.
        findings: Optional structured finding list.
        citations: Optional citation list.

    Returns:
        Status or confirmation string from ``internal_app.memory_ingest_research``.
    """
    from agentic_memory.server import app as internal_app

    try:
        scoped_project_id = public_mcp_project_id(project_id)
        public_mcp_account_id(required=True)
    except PublicMcpTenantError as exc:
        return tenant_error_text(exc)

    return await internal_app.memory_ingest_research(
        type=type,
        content=content,
        project_id=scoped_project_id,
        session_id=session_id,
        source_agent=source_agent,
        title=title,
        research_question=research_question,
        confidence=confidence,
        findings=findings,
        citations=citations,
    )


# Conversation tools reuse tools.register_conversation_tools with the same
# annotation resolver so public clients get identical safety metadata.
register_conversation_tools(
    public_mcp,
    annotation_resolver=public_tool_annotations,
    project_scope_resolver=public_mcp_project_id,
    account_scope_resolver=lambda: public_mcp_account_id(required=True),
)
