"""Shared runtime diagnostics aggregation for operator/support surfaces.

This module builds the **live runtime truth** that the OpenClaw evaluation
showed was missing from the current tool surface. The goal is not another raw
health check. Instead, the contract should answer:

* what is unhealthy right now
* which layer owns the problem
* what evidence backs that conclusion
* what the operator or agent should try next

The implementation intentionally **reuses existing state** rather than creating a
parallel observability system:

* ``am_server.routes.health`` for onboarding/readiness truth
* ``agentic_memory.product.state.ProductStateStore`` for runtime component rows
* ``am_server.metrics.snapshot_metrics`` for request/error counters
* repo/runtime config resolvers for provider and routing provenance

This keeps the diagnostics surface cheap to add, consistent with existing
routes, and understandable to future agents reading the code.
"""

from __future__ import annotations

from datetime import datetime, timezone
import os
from pathlib import Path
from typing import Any

from am_server.auth import deployment_mode
from am_server.dependencies import get_product_store, graph_for_openclaw_workspace
from am_server.metrics import snapshot_metrics
from am_server.neo4j_routing import operator_account_ids, operator_neo4j_configured
from am_server.routes.health import _build_onboarding_contract
from agentic_memory.config import Config, DEFAULT_CONFIG, find_repo_root, resolve_shared_neo4j_config
from agentic_memory.core.extraction_llm import resolve_extraction_llm_config
from agentic_memory.core.runtime_embedding import resolve_embedding_runtime
from agentic_memory.server.repo_identity import resolve_repo_id
from agentic_memory.server.reranking import load_rerank_settings


def _utc_now_iso() -> str:
    """Return a stable UTC timestamp string for diagnostics payloads."""

    return datetime.now(timezone.utc).isoformat()


def _repo_root() -> Path:
    """Return the repository root used for config-aware runtime resolution."""

    return find_repo_root() or Path.cwd()


def _first_set_env(*names: str) -> str | None:
    """Return the first non-empty environment variable name, if any."""

    for name in names:
        if os.getenv(name, "").strip():
            return name
    return None


def _status_evidence(status: str) -> str:
    """Map one status string into a coarse evidence classification."""

    normalized = str(status or "unknown").strip().lower()
    if normalized in {"healthy", "available", "connected", "ok"}:
        return "observed"
    if normalized in {"degraded", "error", "failed", "unavailable", "missing_config"}:
        return "observed"
    return "unavailable"


def _component_relationships(component_name: str) -> tuple[list[str], list[str]]:
    """Return dependency and blocker relationships for one runtime component."""

    relationships = {
        "server": (["process"], ["all_runtime_surfaces"]),
        "mcp": (["backend_http", "api_auth"], ["hosted_mcp_surfaces"]),
        "openclaw_memory": (
            ["backend_http", "api_auth", "neo4j", "conversation_embeddings", "extraction_llm"],
            ["memory_capture", "conversation_retrieval"],
        ),
        "openclaw_context_engine": (
            ["backend_http", "api_auth", "neo4j", "research_embeddings"],
            ["research_retrieval", "augment_context"],
        ),
        "desktop_shell": (["backend_http"], ["desktop_shell"]),
    }
    return relationships.get(component_name, ([], []))


def _embedding_setting_source(
    *,
    module_name: str,
    config: Config,
    field: str,
    default_value: object,
) -> str:
    """Explain where one embedding setting resolved from.

    ``resolve_embedding_runtime`` gives us the final live values. This helper
    answers the equally important operator question: *which config layer won?*
    """

    module_upper = module_name.strip().upper()
    env_override = _first_set_env(f"{module_upper}_EMBEDDING_{field}", f"EMBEDDING_{field}")
    if env_override:
        return f"env:{env_override}"

    module_cfg = config.get_module_config(module_name)
    config_field = {
        "PROVIDER": "embedding_provider",
        "MODEL": "embedding_model",
        "DIMENSIONS": "embedding_dimensions",
    }[field]
    configured_value = module_cfg.get(config_field)
    if configured_value not in (None, "", default_value):
        return f"repo_config:modules.{module_name}.{config_field}"
    if configured_value == default_value and field in {"PROVIDER", "MODEL", "DIMENSIONS"}:
        return f"default_config:modules.{module_name}.{config_field}"
    return f"default_config:modules.{module_name}.{config_field}"


def _embedding_api_key_source(module_name: str, runtime: Any, config: Config) -> str:
    """Return the safe source label for one module embedding credential."""

    module_upper = module_name.strip().upper()
    env_override = _first_set_env(f"{module_upper}_EMBEDDING_API_KEY", "EMBEDDING_API_KEY")
    if env_override:
        return f"env:{env_override}"

    provider_cfg = config.get_embedding_provider_config(runtime.provider)
    if provider_cfg.get("api_key"):
        return f"repo_config:{runtime.provider}.api_key"

    if runtime.provider == "gemini" and runtime.use_vertexai:
        if os.getenv("GOOGLE_GENAI_USE_VERTEXAI", "").strip():
            return "env:GOOGLE_GENAI_USE_VERTEXAI (adc_or_google_auth)"
        return "config:gemini.use_vertexai (adc_or_google_auth)"

    provider_env_map = {
        "openai": ("OPENAI_API_KEY",),
        "gemini": ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
        "nemotron": ("NVIDIA_API_KEY", "NEMOTRON_API_KEY"),
    }
    env_name = _first_set_env(*(provider_env_map.get(runtime.provider, ())))
    if env_name:
        return f"env:{env_name}"
    return "unresolved"


def _build_embedding_provenance(module_name: str, config: Config) -> dict[str, Any]:
    """Return live embedding settings plus safe config-source provenance."""

    runtime = resolve_embedding_runtime(module_name, config=config, repo_root=config.repo_root)
    return {
        "module": module_name,
        "provider": runtime.provider,
        "provider_source": _embedding_setting_source(
            module_name=module_name,
            config=config,
            field="PROVIDER",
            default_value=DEFAULT_CONFIG["modules"][module_name]["embedding_provider"],
        ),
        "model": runtime.model,
        "model_source": _embedding_setting_source(
            module_name=module_name,
            config=config,
            field="MODEL",
            default_value=DEFAULT_CONFIG["modules"][module_name]["embedding_model"],
        ),
        "dimensions": runtime.dimensions,
        "dimensions_source": _embedding_setting_source(
            module_name=module_name,
            config=config,
            field="DIMENSIONS",
            default_value=DEFAULT_CONFIG["modules"][module_name]["embedding_dimensions"],
        ),
        "api_key_resolved": bool(runtime.api_key) or bool(
            runtime.provider == "gemini" and runtime.use_vertexai
        ),
        "api_key_source": _embedding_api_key_source(module_name, runtime, config),
        "base_url": runtime.base_url,
        "base_url_source": (
            f"env:{env_name}"
            if (env_name := _first_set_env(f"{module_name.upper()}_EMBEDDING_BASE_URL", "EMBEDDING_BASE_URL"))
            else f"repo_config:{runtime.provider}.base_url"
            if config.get_embedding_provider_config(runtime.provider).get("base_url")
            else "default_provider"
        ),
        "use_vertexai": runtime.use_vertexai,
        "use_vertexai_source": (
            "env:GOOGLE_GENAI_USE_VERTEXAI"
            if os.getenv("GOOGLE_GENAI_USE_VERTEXAI", "").strip()
            else f"repo_config:{runtime.provider}.use_vertexai"
            if config.get_embedding_provider_config(runtime.provider).get("use_vertexai")
            else "default:false"
        ),
        "project": runtime.project,
        "project_source": (
            f"env:{env_name}"
            if (env_name := _first_set_env(f"{module_name.upper()}_EMBEDDING_PROJECT", "GOOGLE_CLOUD_PROJECT"))
            else f"repo_config:{runtime.provider}.project"
            if config.get_embedding_provider_config(runtime.provider).get("project")
            else "unresolved"
        ),
        "location": runtime.location,
        "location_source": (
            f"env:{env_name}"
            if (env_name := _first_set_env(f"{module_name.upper()}_EMBEDDING_LOCATION", "GOOGLE_CLOUD_LOCATION"))
            else f"repo_config:{runtime.provider}.location"
            if config.get_embedding_provider_config(runtime.provider).get("location")
            else "default:global"
        ),
        "evidence": "observed",
    }


def _build_extraction_llm_provenance() -> dict[str, Any]:
    """Return the live extraction LLM settings plus source labels."""

    config = resolve_extraction_llm_config()
    provider = config.provider
    provider_envs = {
        "groq": ("GROQ_API_KEY",),
        "cerebras": ("CEREBRAS_API_KEY",),
        "openai": ("OPENAI_API_KEY",),
        "gemini": ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
    }
    return {
        "provider": config.provider,
        "provider_source": (
            "env:EXTRACTION_LLM_PROVIDER"
            if os.getenv("EXTRACTION_LLM_PROVIDER", "").strip()
            else "default:groq"
        ),
        "model": config.model,
        "model_source": (
            "env:EXTRACTION_LLM_MODEL"
            if os.getenv("EXTRACTION_LLM_MODEL", "").strip()
            else "env:GROQ_MODEL"
            if provider == "groq" and os.getenv("GROQ_MODEL", "").strip()
            else "default_provider"
        ),
        "base_url": config.base_url,
        "base_url_source": (
            "env:EXTRACTION_LLM_BASE_URL"
            if os.getenv("EXTRACTION_LLM_BASE_URL", "").strip()
            else "default_provider"
        ),
        "api_key_resolved": bool(config.api_key),
        "api_key_source": (
            "env:EXTRACTION_LLM_API_KEY"
            if os.getenv("EXTRACTION_LLM_API_KEY", "").strip()
            else f"env:{env_name}"
            if (env_name := _first_set_env(*(provider_envs.get(provider, ()))))
            else "unresolved"
        ),
        "evidence": "observed",
    }


def _build_reranker_provenance() -> dict[str, Any]:
    """Return the live reranker configuration with safe source labels."""

    settings = load_rerank_settings()
    return {
        "enabled": settings.enabled,
        "enabled_source": "env:AM_RERANK_ENABLED" if os.getenv("AM_RERANK_ENABLED") else "default:false",
        "provider": settings.provider,
        "provider_source": "env:AM_RERANK_PROVIDER" if os.getenv("AM_RERANK_PROVIDER") else "default:cohere",
        "model": settings.model,
        "model_source": "env:AM_RERANK_MODEL" if os.getenv("AM_RERANK_MODEL") else "default:rerank-v4.0-fast",
        "fallback_provider": settings.fallback_provider,
        "fallback_provider_source": (
            "env:AM_RERANK_FALLBACK_PROVIDER"
            if os.getenv("AM_RERANK_FALLBACK_PROVIDER")
            else "default:none"
        ),
        "fallback_model": settings.fallback_model,
        "fallback_model_source": (
            "env:AM_RERANK_FALLBACK_MODEL"
            if os.getenv("AM_RERANK_FALLBACK_MODEL")
            else "unset"
        ),
        "cohere_api_key_source": (
            "env:COHERE_API_KEY" if os.getenv("COHERE_API_KEY", "").strip() else "unresolved"
        ),
        "openrouter_api_key_source": (
            "env:OPENROUTER_API_KEY" if os.getenv("OPENROUTER_API_KEY", "").strip() else "unresolved"
        ),
        "evidence": "observed",
    }


def _build_neo4j_provenance(*, account_id: str | None) -> dict[str, Any]:
    """Return default and operator-routing Neo4j provenance."""

    shared = resolve_shared_neo4j_config()
    operator_enabled = operator_neo4j_configured()
    return {
        "default_graph": {
            "uri": shared["uri"],
            "uri_source": "env:NEO4J_URI" if os.getenv("NEO4J_URI", "").strip() else "default_config:neo4j.uri",
            "user_source": (
                "env:NEO4J_USER"
                if os.getenv("NEO4J_USER", "").strip()
                else "env:NEO4J_USERNAME"
                if os.getenv("NEO4J_USERNAME", "").strip()
                else "default_config:neo4j.user"
            ),
            "password_source": (
                "env:NEO4J_PASSWORD"
                if os.getenv("NEO4J_PASSWORD", "").strip()
                else "default_config:neo4j.password"
            ),
            "repo_config_note": "per-repo neo4j config is ignored by shared runtime resolution",
        },
        "operator_routing": {
            "enabled": operator_enabled,
            "account_ids": sorted(operator_account_ids()),
            "account_ids_source": (
                "env:AM_OPERATOR_ACCOUNT_IDS"
                if os.getenv("AM_OPERATOR_ACCOUNT_IDS", "").strip()
                else "unset"
            ),
            "operator_uri_source": (
                "env:NEO4J_OPERATOR_URI" if os.getenv("NEO4J_OPERATOR_URI", "").strip() else "unset"
            ),
            "operator_user_source": (
                "env:NEO4J_OPERATOR_USER"
                if os.getenv("NEO4J_OPERATOR_USER", "").strip()
                else "env:NEO4J_USER"
                if os.getenv("NEO4J_USER", "").strip()
                else "env:NEO4J_USERNAME"
                if os.getenv("NEO4J_USERNAME", "").strip()
                else "default:neo4j"
            ),
            "operator_password_source": (
                "env:NEO4J_OPERATOR_PASSWORD"
                if os.getenv("NEO4J_OPERATOR_PASSWORD", "").strip()
                else "env:NEO4J_PASSWORD"
                if os.getenv("NEO4J_PASSWORD", "").strip()
                else "unresolved"
            ),
            "active_for_account": (
                bool(account_id and operator_enabled and account_id in operator_account_ids())
                if account_id is not None
                else None
            ),
        },
        "evidence": "observed",
    }


def _safe_graph_status(*, account_id: str | None) -> dict[str, Any]:
    """Return the graph status relevant to the current diagnostics request."""

    try:
        if account_id:
            graph = graph_for_openclaw_workspace(account_id)
            return {
                "connected": graph is not None,
                "graph_source": "account_routed_graph",
                "repo_id": getattr(graph, "repo_id", None) if graph is not None else None,
            }
        from agentic_memory.server.app import get_graph

        graph = get_graph()
        return {
            "connected": graph is not None,
            "graph_source": "default_graph",
            "repo_id": getattr(graph, "repo_id", None) if graph is not None else None,
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "connected": False,
            "graph_source": "error",
            "error": exc.__class__.__name__,
        }


def _build_recent_errors(
    *,
    snapshot: dict[str, Any],
    workspace_id: str | None,
    limit: int,
) -> list[dict[str, Any]]:
    """Return recent/highest-signal normalized failures for diagnostics."""

    rows: list[dict[str, Any]] = []
    for row in snapshot.get("error_counts", []):
        if not isinstance(row, dict):
            continue
        rows.append(
            {
                "code": str(row.get("code") or "unknown"),
                "path": str(row.get("path") or "unknown"),
                "status_code": int(row.get("status_code") or 0),
                "count": int(row.get("count") or 0),
                "source": "metrics:am_api_error_responses_total",
                "evidence": "observed",
            }
        )

    for row in snapshot.get("openclaw_ingest_error_counts", []):
        if not isinstance(row, dict):
            continue
        if workspace_id and str(row.get("workspace_id") or "") != workspace_id:
            continue
        rows.append(
            {
                "code": str(row.get("error_code") or "unknown"),
                "path": "/openclaw/memory/ingest-turn",
                "status_code": 500,
                "count": int(row.get("count") or 0),
                "workspace_id": str(row.get("workspace_id") or "") or None,
                "source": "metrics:am_ingest_errors_total",
                "evidence": "observed",
            }
        )

    rows.sort(
        key=lambda row: (
            -int(row.get("count") or 0),
            -int(row.get("status_code") or 0),
            str(row.get("code") or ""),
        )
    )
    return rows[: max(1, int(limit))]


def _build_resolution_state(
    *,
    state: dict[str, Any],
    workspace_id: str | None,
    account_id: str | None,
    agent_id: str | None,
    session_id: str | None,
    project_id: str | None,
    repo_id: str | None,
) -> dict[str, Any]:
    """Explain how this diagnostics request maps onto current OpenClaw state."""

    integrations = state.get("integrations", [])
    matching_sessions = []
    for integration in integrations:
        if not isinstance(integration, dict):
            continue
        config = integration.get("config")
        if integration.get("surface") != "openclaw" or not isinstance(config, dict):
            continue
        if workspace_id and str(config.get("workspace_id") or "") != workspace_id:
            continue
        if agent_id and str(config.get("agent_id") or "") != agent_id:
            continue
        if session_id and str(config.get("session_id") or "") != session_id:
            continue
        matching_sessions.append(
            {
                "workspace_id": str(config.get("workspace_id") or ""),
                "agent_id": str(config.get("agent_id") or ""),
                "session_id": str(config.get("session_id") or ""),
                "project_id": str(config.get("project_id") or "") or None,
                "status": str(integration.get("status") or "unknown"),
            }
        )

    active_project_bindings = []
    for binding in state.get("active_projects", []):
        if not isinstance(binding, dict):
            continue
        if workspace_id and str(binding.get("workspace_id") or "") != workspace_id:
            continue
        if agent_id and str(binding.get("agent_id") or "") != agent_id:
            continue
        if session_id and str(binding.get("session_id") or "") != session_id:
            continue
        active_project_bindings.append(binding)

    repo_resolution = None
    if repo_id:
        graph_status = _safe_graph_status(account_id=account_id)
        if graph_status.get("connected"):
            try:
                graph = (
                    graph_for_openclaw_workspace(account_id)
                    if account_id
                    else __import__("agentic_memory.server.app", fromlist=["get_graph"]).get_graph()
                )
                if graph is not None:
                    repo_resolution = resolve_repo_id(graph, repo_id).to_dict()
            except Exception as exc:  # noqa: BLE001
                repo_resolution = {
                    "requested_repo_id": repo_id,
                    "repo_resolution_status": "diagnostics_resolution_failed",
                    "message": exc.__class__.__name__,
                }

    return {
        "requested_scope": {
            "workspace_id": workspace_id,
            "agent_id": agent_id,
            "session_id": session_id,
            "project_id": project_id,
            "repo_id": repo_id,
        },
        "matching_sessions": matching_sessions,
        "active_project_bindings": active_project_bindings,
        "repo_resolution": repo_resolution,
        "evidence": "observed",
    }


def _recommended_action_for_error(error_code: str) -> str | None:
    """Return the shortest operator action for one known normalized error code."""

    actions = {
        "auth_missing_api_key": "Configure a backend API key and retry the request.",
        "workspace_access_denied": "Use a key bound to the requested workspace_id or switch to the correct workspace.",
        "unknown_repo_id": "Call list_project_and_repo_ids and retry with the exact resolved repo_id.",
        "temporal_retrieval_unavailable": "Inspect temporal bridge availability and avoid project-scoped retrieval until the bridge is healthy.",
        "internal_server_error": "Inspect degraded components and correlated backend logs for the request id.",
        "resource_exhausted": "Switch embedding credentials/provider or reduce load until provider quota recovers.",
    }
    return actions.get(error_code)


def _build_recommended_actions(
    *,
    onboarding: Any,
    components: list[dict[str, Any]],
    recent_errors: list[dict[str, Any]],
    graph_status: dict[str, Any],
) -> list[str]:
    """Return the deduplicated next actions for the current runtime state."""

    actions: list[str] = []
    if not onboarding.readiness.setup_ready:
        actions.append("Run `openclaw agentic-memory doctor` and fix the blocking onboarding services first.")
    if not graph_status.get("connected"):
        actions.append("Verify Neo4j connectivity for the active graph target before retrying search or ingest.")
    for component in components:
        if component.get("status") not in {"healthy", "available"}:
            blocker_for = component.get("blocker_for") or []
            actions.append(
                f"Repair component `{component['component']}`; it is currently blocking {', '.join(blocker_for) or 'dependent runtime surfaces'}."
            )
    for error in recent_errors:
        action = _recommended_action_for_error(str(error.get("code") or ""))
        if action:
            actions.append(action)
    deduped: list[str] = []
    for action in actions:
        if action not in deduped:
            deduped.append(action)
    return deduped[:6]


def _build_capabilities(
    *,
    onboarding: Any,
    components: list[dict[str, Any]],
    graph_status: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    """Summarize the user-facing capabilities most relevant to support."""

    component_by_name = {component["component"]: component for component in components}
    memory_component = component_by_name.get("openclaw_memory", {})
    context_component = component_by_name.get("openclaw_context_engine", {})
    return {
        "memory_capture": {
            "status": memory_component.get("status", "unknown"),
            "evidence": _status_evidence(memory_component.get("status", "unknown")),
            "summary": "OpenClaw turn ingest and memory search pipeline health.",
        },
        "conversation_retrieval": {
            "status": "healthy" if onboarding.readiness.capture_only_ready else "degraded",
            "evidence": "inferred",
            "summary": "Conversation retrieval depends on the memory pipeline and, when project-scoped, temporal readiness.",
        },
        "research_retrieval": {
            "status": context_component.get("status", "unknown"),
            "evidence": _status_evidence(context_component.get("status", "unknown")),
            "summary": "Context-engine and research retrieval health.",
        },
        "code_search": {
            "status": "healthy" if graph_status.get("connected") else "degraded",
            "evidence": "inferred",
            "summary": "Code search requires a live graph plus the configured code embedding runtime.",
        },
        "hosted_mcp_surfaces": {
            "status": "healthy"
            if any(component.get("component") == "mcp" and component.get("status") in {"healthy", "available"} for component in components)
            else "degraded",
            "evidence": "inferred",
            "summary": "Hosted MCP surfaces and their auth/tool mounts.",
        },
    }


def build_runtime_diagnostics(
    *,
    request_id: str | None = None,
    workspace_id: str | None = None,
    account_id: str | None = None,
    agent_id: str | None = None,
    session_id: str | None = None,
    project_id: str | None = None,
    repo_id: str | None = None,
    component: str | None = None,
    limit_recent_errors: int = 5,
) -> dict[str, Any]:
    """Build the machine-readable runtime diagnostics payload.

    Args:
        request_id: Optional correlated request id from the current HTTP/MCP call.
        workspace_id: Optional OpenClaw workspace filter.
        account_id: Optional authenticated account id used for graph routing.
        agent_id: Optional OpenClaw agent filter.
        session_id: Optional OpenClaw session filter.
        project_id: Optional project scope the caller is investigating.
        repo_id: Optional repo scope the caller is investigating.
        component: Optional runtime component name to narrow the component list.
        limit_recent_errors: Maximum number of normalized error rows to include.

    Returns:
        A structured diagnostics payload designed for support workflows and
        agent-visible runtime reasoning.
    """

    config = Config(_repo_root())
    onboarding = _build_onboarding_contract()
    state = get_product_store().status_payload()
    snapshot = snapshot_metrics()
    graph_status = _safe_graph_status(account_id=account_id)

    raw_components = state.get("runtime", {}).get("components", {})
    components: list[dict[str, Any]] = []
    for name, payload in sorted(raw_components.items()):
        if not isinstance(payload, dict):
            continue
        if component and name != component:
            continue
        depends_on, blocker_for = _component_relationships(name)
        components.append(
            {
                "component": name,
                "status": str(payload.get("status") or "unknown"),
                "updated_at": str(payload.get("updated_at") or "") or None,
                "details": payload.get("details", {}) if isinstance(payload.get("details"), dict) else {},
                "depends_on": depends_on,
                "blocker_for": blocker_for,
                "evidence": _status_evidence(str(payload.get("status") or "unknown")),
            }
        )

    recent_errors = _build_recent_errors(
        snapshot=snapshot,
        workspace_id=workspace_id,
        limit=limit_recent_errors,
    )
    blocking_layers: list[str] = []
    if not onboarding.readiness.capture_only_ready:
        blocking_layers.append("onboarding")
    if any(component["status"] not in {"healthy", "available"} for component in components):
        blocking_layers.append("runtime_components")
    if recent_errors:
        blocking_layers.append("normalized_api_errors")
    if not graph_status.get("connected"):
        blocking_layers.append("graph")

    payload = {
        "status": "ok",
        "summary": {
            "status": "healthy" if not blocking_layers else "degraded",
            "generated_at": _utc_now_iso(),
            "request_correlation_id": request_id,
            "blocking_layers": blocking_layers,
            "deployment_mode": deployment_mode(),
            "capture_only_ready": onboarding.readiness.capture_only_ready,
            "augment_context_ready": onboarding.readiness.augment_context_ready,
            "public_mcp_publication_ready": onboarding.readiness.public_mcp_publication_ready,
            "evidence": "observed",
        },
        "capabilities": _build_capabilities(
            onboarding=onboarding,
            components=components,
            graph_status=graph_status,
        ),
        "components": components,
        "dependencies": [
            {
                "service_id": service.service_id,
                "label": service.label,
                "status": service.status,
                "required": service.required,
                "summary": service.summary,
                "depends_on": service.depends_on,
                "component": service.component,
                "details": service.details,
                "evidence": _status_evidence(service.status),
            }
            for service in [*onboarding.required_services, *onboarding.optional_services]
            if not component or service.component == component or service.service_id == component
        ],
        "config_provenance": {
            "deployment_mode": {
                "value": deployment_mode(),
                "source": (
                    "env:AGENTIC_MEMORY_DEPLOYMENT_MODE"
                    if os.getenv("AGENTIC_MEMORY_DEPLOYMENT_MODE", "").strip()
                    else "default:self_hosted"
                ),
                "evidence": "observed",
            },
            "auth_strategy": {
                "value": onboarding.auth_strategy,
                "source": "derived:deployment_mode",
                "evidence": "inferred",
            },
            "provider_key_mode": {
                "value": onboarding.provider_key_mode,
                "source": "derived:deployment_mode",
                "evidence": "inferred",
            },
            "hosted_base_url": {
                "value": onboarding.hosted_base_url,
                "source": (
                    "env:AGENTIC_MEMORY_HOSTED_BASE_URL"
                    if os.getenv("AGENTIC_MEMORY_HOSTED_BASE_URL", "").strip()
                    else "unset"
                ),
                "evidence": "observed",
            },
            "neo4j": _build_neo4j_provenance(account_id=account_id),
            "embeddings": {
                module_name: _build_embedding_provenance(module_name, config)
                for module_name in ("code", "web", "chat")
            },
            "extraction_llm": _build_extraction_llm_provenance(),
            "reranker": _build_reranker_provenance(),
        },
        "recent_errors": recent_errors,
        "resolution_state": _build_resolution_state(
            state=state,
            workspace_id=workspace_id,
            account_id=account_id,
            agent_id=agent_id,
            session_id=session_id,
            project_id=project_id,
            repo_id=repo_id,
        ),
        "recommended_actions": _build_recommended_actions(
            onboarding=onboarding,
            components=components,
            recent_errors=recent_errors,
            graph_status=graph_status,
        ),
        "evidence": {
            "summary": "observed",
            "capabilities": "inferred",
            "config_provenance": "observed",
            "recent_errors": "observed",
            "resolution_state": "observed",
        },
    }
    return payload


def _format_embedding_line(module_name: str, provenance: dict[str, Any]) -> str:
    """Render one embedding runtime in the diagnostics text.

    The structured diagnostics payload already carries full embedding
    provenance. This line exists for agent-facing tools, where the model needs
    the active provider/model/credential source inline instead of having to
    inspect nested JSON. That is the difference between "code search is
    healthy" and "code search is using Gemini via GOOGLE_API_KEY".
    """

    provider = provenance.get("provider", "unknown")
    model = provenance.get("model", "unknown")
    dimensions = provenance.get("dimensions", "unknown")
    provider_source = provenance.get("provider_source", "unknown")
    model_source = provenance.get("model_source", "unknown")
    credential_source = provenance.get("api_key_source", "unknown")
    credential_state = "resolved" if provenance.get("api_key_resolved") else "unresolved"

    details = [
        f"provider source: `{provider_source}`",
        f"model source: `{model_source}`",
        f"dimensions: `{dimensions}`",
        f"credential: `{credential_state}` via `{credential_source}`",
    ]
    if provenance.get("use_vertexai"):
        project = provenance.get("project") or "unresolved"
        location = provenance.get("location") or "global"
        details.append(f"Vertex AI project/location: `{project}` / `{location}`")
    elif provenance.get("base_url"):
        details.append(f"base URL source: `{provenance.get('base_url_source', 'unknown')}`")

    return f"- {module_name.title()} embeddings: `{provider}` / `{model}` ({'; '.join(details)})"


def format_runtime_diagnostics_text(payload: dict[str, Any]) -> str:
    """Render the diagnostics payload as concise agent-readable text."""

    summary = payload.get("summary", {})
    lines = [
        "## Runtime Diagnostics",
        "",
        f"Overall status: `{summary.get('status', 'unknown')}`",
        f"Generated at: `{summary.get('generated_at', 'unknown')}`",
    ]
    if summary.get("request_correlation_id"):
        lines.append(f"Request ID: `{summary['request_correlation_id']}`")
    blocking_layers = summary.get("blocking_layers") or []
    if blocking_layers:
        lines.append(f"Blocking layers: {', '.join(f'`{item}`' for item in blocking_layers)}")

    lines.extend(["", "Capabilities:"])
    for name, capability in (payload.get("capabilities") or {}).items():
        lines.append(f"- `{name}`: `{capability.get('status', 'unknown')}` — {capability.get('summary', '')}")

    components = payload.get("components") or []
    if components:
        lines.extend(["", "Components:"])
        for component in components:
            lines.append(
                f"- `{component['component']}`: `{component['status']}`"
                + (
                    f" (blocks {', '.join(component.get('blocker_for') or [])})"
                    if component.get("blocker_for")
                    else ""
                )
            )

    recent_errors = payload.get("recent_errors") or []
    if recent_errors:
        lines.extend(["", "Recent errors:"])
        for error in recent_errors:
            lines.append(
                f"- `{error['code']}` on `{error['path']}` "
                f"(status {error['status_code']}, count {error['count']})"
            )

    actions = payload.get("recommended_actions") or []
    if actions:
        lines.extend(["", "Recommended actions:"])
        for action in actions:
            lines.append(f"- {action}")

    config = payload.get("config_provenance") or {}
    if config:
        lines.extend(["", "Config provenance:"])
        deployment = config.get("deployment_mode") or {}
        lines.append(
            f"- Deployment mode: `{deployment.get('value', 'unknown')}` "
            f"(source: `{deployment.get('source', 'unknown')}`)"
        )
        neo4j = config.get("neo4j") or {}
        default_graph = neo4j.get("default_graph") or {}
        lines.append(
            f"- Neo4j URI: `{default_graph.get('uri', 'unknown')}` "
            f"(source: `{default_graph.get('uri_source', 'unknown')}`)"
        )
        embeddings = config.get("embeddings") or {}
        for module_name in ("code", "web", "chat"):
            provenance = embeddings.get(module_name)
            if isinstance(provenance, dict):
                lines.append(_format_embedding_line(module_name, provenance))
        extraction = config.get("extraction_llm") or {}
        lines.append(
            f"- Extraction LLM: `{extraction.get('provider', 'unknown')}` / "
            f"`{extraction.get('model', 'unknown')}`"
        )
        reranker = config.get("reranker") or {}
        lines.append(
            f"- Reranker: `{reranker.get('provider', 'unknown')}` "
            f"(enabled: `{reranker.get('enabled', False)}`)"
        )

    return "\n".join(lines).strip()
