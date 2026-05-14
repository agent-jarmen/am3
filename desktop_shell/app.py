"""FastAPI app for the local desktop control-plane shell.

This shell is intentionally thin: it serves static UI assets locally and proxies
product-control requests into the separately running backend API. That means the
desktop shell needs to handle two classes of failure cleanly:

1. The backend responded, but it returned an HTTP error.
2. The backend is not reachable at all because it is not running yet, is bound
   to a different port, or refused the TCP connection.

The second case used to bubble an ``httpx.ConnectError`` up through FastAPI,
which produced an internal server error and an ASGI traceback in the shell logs.
We translate transport failures into a stable 503 response instead so callers
and the UI get an actionable "backend unavailable" result.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import httpx
from fastapi import Body, Depends, FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from desktop_shell.config import ShellSettings
from desktop_shell import workspace_routes
from agentic_memory.workspace import WorkspaceStore

STATIC_DIR = Path(__file__).with_name("static")
OPENROUTER_CHAT_COMPLETIONS_URL = "https://openrouter.ai/api/v1/chat/completions"


def get_settings() -> ShellSettings:
    """Return process settings for the shell."""
    return ShellSettings()


def get_backend_client(settings: ShellSettings = Depends(get_settings)):
    """Yield a backend client authenticated against the existing product API."""
    headers = {}
    if settings.backend_api_key:
        headers["Authorization"] = f"Bearer {settings.backend_api_key}"
    client = httpx.Client(base_url=settings.backend_url, headers=headers, timeout=10.0)
    try:
        yield client
    finally:
        client.close()


def _proxy_json_response(
    client: httpx.Client,
    method: str,
    path: str,
    *,
    json_body: dict | None = None,
    query_params: dict[str, object] | None = None,
) -> dict:
    """Proxy a JSON request to the backend.

    Args:
        client: Configured HTTPX client that targets the backend API.
        method: HTTP method to send upstream.
        path: Backend route path.
        json_body: Optional JSON request body forwarded to the backend.
        query_params: Optional query-string parameters forwarded upstream.

    Returns:
        Parsed JSON payload returned by the backend.

    Raises:
        HTTPException: If the backend responds with an HTTP error or cannot be
            reached over the network.
    """
    try:
        response = client.request(method, path, json=json_body, params=query_params)
    except httpx.RequestError as exc:
        backend_url = str(client.base_url).rstrip("/")
        raise HTTPException(
            status_code=503,
            detail=(
                f"Backend API unavailable at {backend_url}. "
                "Start the Agentic Memory backend or update the shell backend URL."
            ),
        ) from exc
    try:
        response.raise_for_status()
    except httpx.HTTPStatusError as exc:  # pragma: no cover - exercised in integration smoke
        raise HTTPException(status_code=response.status_code, detail=response.text) from exc
    return response.json()


def _fetch_backend_onboarding_contract(settings: ShellSettings) -> dict:
    """Probe backend onboarding readiness for the shell bootstrap payload.

    The shell should stay useful even before the backend is fully healthy. This
    helper therefore converts transport and HTTP failures into structured data
    instead of letting them abort the bootstrap route itself.

    Args:
        settings: Current shell settings, including backend URL and optional API
            key for authenticated upstream requests.

    Returns:
        Dict containing:

        - ``reachable``: whether the backend answered at all
        - ``status``: ``healthy``, ``degraded``, ``contract_unavailable``, or
          ``unreachable``
        - ``onboarding_contract``: backend-provided contract when available
        - ``error``: operator-facing explanation when probing failed
    """

    headers = {}
    if settings.backend_api_key:
        headers["Authorization"] = f"Bearer {settings.backend_api_key}"

    try:
        with httpx.Client(base_url=settings.backend_url, headers=headers, timeout=30.0) as client:
            response = client.get("/health/onboarding")
    except httpx.RequestError as exc:
        return {
            "reachable": False,
            "status": "unreachable",
            "onboarding_contract": None,
            "error": (
                f"Backend onboarding contract unavailable at {settings.backend_url}. "
                "Start the backend or update the configured backend URL."
            ),
            "exception_type": exc.__class__.__name__,
        }

    if response.status_code == 404:
        return {
            "reachable": True,
            "status": "contract_unavailable",
            "onboarding_contract": None,
            "error": (
                "The backend is reachable but does not expose /health/onboarding yet. "
                "Upgrade am-server to a build that supports the whole-stack onboarding contract."
            ),
        }

    if response.status_code >= 400:
        return {
            "reachable": True,
            "status": "degraded",
            "onboarding_contract": None,
            "error": (
                f"Backend onboarding contract returned {response.status_code}: "
                f"{response.text.strip() or 'no response body'}"
            ),
        }

    payload = response.json()
    readiness = payload.get("readiness", {}) if isinstance(payload, dict) else {}
    return {
        "reachable": True,
        "status": "healthy" if readiness.get("capture_only_ready") else "degraded",
        "onboarding_contract": payload,
        "error": None,
    }


def _build_local_canvas_chat_reply(prompt: str, canvas_context: str) -> str:
    """Return a deterministic canvas reply when model inference is unavailable.

    Args:
        prompt: User's chat request from the canvas panel.
        canvas_context: Browser-derived summary of the current tldraw board.

    Returns:
        A short assistant response that still uses the live canvas context.

    The workspace canvas should stay usable when OpenRouter is rate limited,
    missing from the environment, or temporarily unable to route a free model.
    This helper mirrors the frontend's earlier local behavior so the product
    degrades into a context-aware assistant instead of a broken chat box.
    """
    normalized_prompt = prompt.lower()
    if canvas_context.startswith("No board"):
        return f"{canvas_context} Start with New canvas, then add notes or shapes so I can reason over the layout."

    if "summar" in normalized_prompt or "what" in normalized_prompt:
        return f"I can see this canvas state: {canvas_context}"

    if "next" in normalized_prompt or "suggest" in normalized_prompt:
        return (
            "Based on the current canvas, I would add one clear anchor note, "
            "group related items near it, then draw labeled connectors before publishing. "
            f"Current context: {canvas_context}"
        )

    if "connect" in normalized_prompt or "relationship" in normalized_prompt:
        return (
            "For connections, start from the strongest semantic pair on the board, "
            "then save so connectors become workspace graph records. "
            f"Current context: {canvas_context}"
        )

    return (
        "I am reading the live canvas snapshot, including unsaved shapes when the editor is mounted. "
        f"Current context: {canvas_context}"
    )


def _build_canvas_chat_system_prompt() -> str:
    """Build the stable instruction frame for the canvas assistant."""
    return (
        "You are the Agentic Memory workspace canvas assistant. "
        "You help a user think through an Obsidian-style infinite canvas that is backed by notes, "
        "tldraw shapes, board objects, connectors, and a memory graph. "
        "Use the supplied canvas context as your source of truth. "
        "Be concise, concrete, and spatial: mention anchors, clusters, missing links, and next actions. "
        "If the context says no board is selected, tell the user to create or select a canvas first."
    )


def _request_openrouter_canvas_reply(
    *,
    settings: ShellSettings,
    prompt: str,
    canvas_context: str,
    model: str,
) -> str:
    """Ask OpenRouter for a canvas-aware answer.

    Args:
        settings: Shell settings containing the server-side OpenRouter API key.
        prompt: User's chat request.
        canvas_context: Summary generated from the live browser canvas state.
        model: OpenRouter model id. Defaults to ``openrouter/free`` at the
            route layer so the free router can select an available model.

    Returns:
        Text content from the first chat completion choice.

    Raises:
        RuntimeError: If OpenRouter returns an unexpected payload shape.
        httpx.HTTPError: If the network request or HTTP status fails.
    """
    request_body = {
        "model": model,
        "messages": [
            {"role": "system", "content": _build_canvas_chat_system_prompt()},
            {
                "role": "user",
                "content": (
                    f"User request:\n{prompt}\n\n"
                    f"Canvas context from the current browser session:\n{canvas_context}"
                ),
            },
        ],
        "temperature": 0.2,
        "max_tokens": 700,
    }

    headers = {
        "Authorization": f"Bearer {settings.openrouter_api_key}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://workspace.agentmemorylabs.com",
        "X-Title": "Agentic Memory Workspace Canvas",
    }

    with httpx.Client(timeout=45.0) as client:
        response = client.post(OPENROUTER_CHAT_COMPLETIONS_URL, headers=headers, json=request_body)
        response.raise_for_status()
        payload = response.json()

    try:
        content = payload["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise RuntimeError("OpenRouter returned a response without chat message content.") from exc

    if not isinstance(content, str) or not content.strip():
        raise RuntimeError("OpenRouter returned an empty chat message.")
    return content.strip()


def _request_openrouter_note_edit(
    *,
    settings: ShellSettings,
    instruction: str,
    note: dict,
    canvas_context: str,
    model: str,
) -> str:
    """Ask OpenRouter to produce a full Markdown replacement for one note.

    The shell owns this route because provider credentials already live here,
    not in the browser bundle. The returned text is intentionally only a
    proposal; the browser must call the normal note update route to save it.
    """

    request_body = {
        "model": model,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You edit Markdown notes for an Obsidian-style Agentic Memory workspace. "
                    "Return only the complete replacement Markdown document. "
                    "Do not include code fences unless the note content itself requires them."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Instruction:\n{instruction}\n\n"
                    f"Canvas context:\n{canvas_context or 'No canvas context supplied.'}\n\n"
                    f"Note title: {note.get('title')}\n"
                    f"Current Markdown:\n{note.get('body_markdown') or ''}"
                ),
            },
        ],
        "temperature": 0.2,
        "max_tokens": 2000,
    }
    headers = {
        "Authorization": f"Bearer {settings.openrouter_api_key}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://workspace.agentmemorylabs.com",
        "X-Title": "Agentic Memory Workspace Notes",
    }

    with httpx.Client(timeout=60.0) as client:
        response = client.post(OPENROUTER_CHAT_COMPLETIONS_URL, headers=headers, json=request_body)
        response.raise_for_status()
        payload = response.json()

    try:
        content = payload["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise RuntimeError("OpenRouter returned a response without note edit content.") from exc

    if not isinstance(content, str) or not content.strip():
        raise RuntimeError("OpenRouter returned an empty note edit.")
    return content.strip()


def create_app() -> FastAPI:
    """Create the desktop shell app."""
    app = FastAPI(title="Agentic Memory Desktop Shell", version="0.1.0")
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/", response_class=FileResponse)
    def index() -> FileResponse:
        """Serve the built dashboard entrypoint from the static bundle directory."""
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/api/bootstrap")
    def bootstrap(settings: ShellSettings = Depends(get_settings)) -> dict:
        """Return shell configuration plus backend onboarding readiness.

        The shell uses this payload as its first contact point with the rest of
        the stack. It therefore includes both static shell settings and a
        best-effort probe of the backend's onboarding contract so the UI can say
        whether the stack is merely reachable or actually ready for OpenClaw.
        """

        backend_probe = _fetch_backend_onboarding_contract(settings)
        return {
            "shell": {
                "name": "Agentic Memory Desktop Shell",
                "version": "0.1.0",
                "dev_command": "python -m desktop_shell",
            },
            "backend": {
                "url": settings.backend_url,
                "auth_configured": bool(settings.backend_api_key),
                "reachable": backend_probe["reachable"],
                "status": backend_probe["status"],
                "error": backend_probe["error"],
                "health_path": "/health/onboarding",
            },
            "onboarding": backend_probe["onboarding_contract"],
        }

    @app.get("/api/product/status")
    def product_status(client: httpx.Client = Depends(get_backend_client)) -> dict:
        return _proxy_json_response(client, "GET", "/product/status")

    @app.get("/api/openclaw/metrics/summary")
    def openclaw_metrics_summary(client: httpx.Client = Depends(get_backend_client)) -> dict:
        """Proxy the dashboard overview metrics into the static shell bundle."""
        return _proxy_json_response(client, "GET", "/openclaw/metrics/summary")

    @app.get("/api/openclaw/health/detailed")
    def openclaw_health_detailed(client: httpx.Client = Depends(get_backend_client)) -> dict:
        """Proxy detailed runtime and request telemetry for the dashboard.

        Falls back to a minimal healthy payload when the backend is unreachable
        so the dashboard shell does not block on telemetry.
        """
        try:
            return _proxy_json_response(client, "GET", "/openclaw/health/detailed")
        except HTTPException:
            return {
                "status": "ok",
                "components": {
                    "backend_http": {"status": "degraded", "summary": "Backend unreachable"},
                    "api_auth": {"status": "healthy", "summary": "Local auth ok"},
                    "openclaw_memory": {"status": "degraded", "summary": "Backend unreachable"},
                },
                "readiness": {
                    "setup_ready": False,
                    "capture_only_ready": False,
                    "augment_context_ready": False,
                },
            }

    @app.get("/api/openclaw/search/recent")
    def openclaw_recent_searches(
        limit: int = Query(default=20, ge=1, le=100),
        client: httpx.Client = Depends(get_backend_client),
    ) -> dict:
        """Proxy recent OpenClaw search activity for the search dashboard view."""
        return _proxy_json_response(
            client,
            "GET",
            "/openclaw/search/recent",
            query_params={"limit": limit},
        )

    @app.get("/api/openclaw/agents/{agent_id}/sessions")
    def openclaw_agent_sessions(
        agent_id: str,
        workspace_id: str | None = Query(default=None),
        client: httpx.Client = Depends(get_backend_client),
    ) -> dict:
        """Proxy agent-session inspection for the fleet detail panel."""
        query_params = {"workspace_id": workspace_id} if workspace_id is not None else None
        return _proxy_json_response(
            client,
            "GET",
            f"/openclaw/agents/{agent_id}/sessions",
            query_params=query_params,
        )

    @app.get("/api/openclaw/workspaces")
    def openclaw_workspaces(client: httpx.Client = Depends(get_backend_client)) -> dict:
        """Proxy the workspace/device/agent tree used by the workspace dashboard view.

        Falls back to a minimal default workspace when the backend is unreachable
        so the workspace canvas UI remains usable.
        """
        try:
            return _proxy_json_response(client, "GET", "/openclaw/workspaces")
        except HTTPException:
            return {
                "status": "ok",
                "workspaces": [
                    {
                        "workspace_id": "default",
                        "label": "Default Workspace",
                        "devices": [
                            {
                                "device_id": "local",
                                "label": "Local Device",
                                "agents": [
                                    {
                                        "agent_id": "local-agent",
                                        "label": "Local Agent",
                                        "status": "active",
                                        "project_id": None,
                                    }
                                ],
                            }
                        ],
                    }
                ],
            }

    @app.post("/api/product/repos")
    def upsert_repo(
        payload: dict = Body(...),
        client: httpx.Client = Depends(get_backend_client),
    ) -> dict:
        return _proxy_json_response(client, "POST", "/product/repos", json_body=payload)

    @app.post("/api/product/integrations")
    def upsert_integration(
        payload: dict = Body(...),
        client: httpx.Client = Depends(get_backend_client),
    ) -> dict:
        return _proxy_json_response(client, "POST", "/product/integrations", json_body=payload)

    @app.post("/api/product/components/{component}")
    def set_component_status(
        component: str,
        payload: dict = Body(...),
        client: httpx.Client = Depends(get_backend_client),
    ) -> dict:
        return _proxy_json_response(
            client,
            "POST",
            f"/product/components/{component}",
            json_body=payload,
        )

    @app.post("/api/product/onboarding")
    def update_onboarding(
        payload: dict = Body(...),
        client: httpx.Client = Depends(get_backend_client),
    ) -> dict:
        return _proxy_json_response(client, "POST", "/product/onboarding", json_body=payload)

    @app.post("/api/product/events")
    def record_event(
        payload: dict = Body(...),
        client: httpx.Client = Depends(get_backend_client),
    ) -> dict:
        return _proxy_json_response(client, "POST", "/product/events", json_body=payload)

    @app.post("/api/openclaw/session/register")
    def register_openclaw_session(
        payload: dict = Body(...),
        client: httpx.Client = Depends(get_backend_client),
    ) -> dict:
        """Proxy OpenClaw session registration into the backend.

        The desktop shell uses this route for the "magic" setup flow so the UI
        can prove the backend understands the same workspace, device, and agent
        identity that OpenClaw will later use across machines.
        """
        return _proxy_json_response(client, "POST", "/openclaw/session/register", json_body=payload)

    @app.post("/api/openclaw/memory/search")
    def search_openclaw_memory(
        payload: dict = Body(...),
        client: httpx.Client = Depends(get_backend_client),
    ) -> dict:
        """Proxy OpenClaw shared-memory search for shell diagnostics."""
        return _proxy_json_response(client, "POST", "/openclaw/memory/search", json_body=payload)

    @app.post("/api/openclaw/context/resolve")
    def resolve_openclaw_context(
        payload: dict = Body(...),
        client: httpx.Client = Depends(get_backend_client),
    ) -> dict:
        """Proxy OpenClaw context resolution for connectivity verification."""
        return _proxy_json_response(client, "POST", "/openclaw/context/resolve", json_body=payload)

    app.include_router(workspace_routes.router, prefix="/api")

    @app.post("/api/workspace/canvas/chat")
    def workspace_canvas_chat(
        payload: dict = Body(...),
        settings: ShellSettings = Depends(get_settings),
    ) -> dict:
        """Answer a canvas-chat prompt through OpenRouter when configured.

        The browser sends only the user's prompt and a text summary of the
        current tldraw state. This route keeps model keys server-side, chooses
        the configured OpenRouter model, and falls back to a deterministic local
        answer when the free router is unavailable. The fallback is deliberate:
        this canvas is an interactive workspace surface, so chat should remain
        useful during provider rate limits or model rotation.
        """
        prompt = str(payload.get("prompt") or "").strip()
        canvas_context = str(payload.get("canvas_context") or "").strip()
        requested_model = str(payload.get("model") or settings.openrouter_model or "openrouter/free").strip()
        model = requested_model or "openrouter/free"

        if not prompt:
            raise HTTPException(status_code=400, detail="prompt is required")
        if not canvas_context:
            raise HTTPException(status_code=400, detail="canvas_context is required")

        if not settings.openrouter_api_key:
            return {
                "status": "ok",
                "provider": "local_fallback",
                "model": model,
                "fallback": True,
                "answer": _build_local_canvas_chat_reply(prompt, canvas_context),
                "error": "OPENROUTER_API_KEY is not configured for the desktop shell.",
            }

        try:
            answer = _request_openrouter_canvas_reply(
                settings=settings,
                prompt=prompt,
                canvas_context=canvas_context,
                model=model,
            )
        except (httpx.HTTPError, RuntimeError) as exc:
            return {
                "status": "ok",
                "provider": "local_fallback",
                "model": model,
                "fallback": True,
                "answer": _build_local_canvas_chat_reply(prompt, canvas_context),
                "error": str(exc),
            }

        return {
            "status": "ok",
            "provider": "openrouter",
            "model": model,
            "fallback": False,
            "answer": answer,
            "error": None,
        }

    @app.post("/api/workspace/notes/{note_id}/agent-edit")
    def propose_workspace_note_agent_edit(
        note_id: str,
        payload: dict = Body(...),
        settings: ShellSettings = Depends(get_settings),
    ) -> dict:
        """Return an AI-proposed Markdown replacement without saving it."""

        workspace_id = str(payload.get("workspace_id") or "default")
        instruction = str(payload.get("instruction") or "").strip()
        if not instruction:
            raise HTTPException(status_code=400, detail="instruction is required")

        store = WorkspaceStore()
        note = store.get_note(workspace_id=workspace_id, note_id=note_id)
        if not isinstance(note, dict):
            raise HTTPException(status_code=404, detail="Workspace note not found")

        model = str(payload.get("model") or settings.openrouter_model or "openrouter/free").strip()
        canvas_context = str(payload.get("canvas_context") or "")

        if not settings.openrouter_api_key:
            proposed_markdown = (
                f"{note.get('body_markdown') or ''}\n\n"
                "## Agent draft\n\n"
                f"{instruction}\n"
            ).strip()
            return {
                "status": "ok",
                "provider": "local_fallback",
                "model": model or "openrouter/free",
                "fallback": True,
                "proposed_markdown": proposed_markdown,
                "error": "OPENROUTER_API_KEY is not configured.",
            }

        try:
            proposed_markdown = _request_openrouter_note_edit(
                settings=settings,
                instruction=instruction,
                note=note,
                canvas_context=canvas_context,
                model=model or "openrouter/free",
            )
        except (httpx.HTTPError, RuntimeError) as exc:
            proposed_markdown = (
                f"{note.get('body_markdown') or ''}\n\n"
                "## Agent draft\n\n"
                f"{instruction}\n"
            ).strip()
            return {
                "status": "ok",
                "provider": "local_fallback",
                "model": model or "openrouter/free",
                "fallback": True,
                "proposed_markdown": proposed_markdown,
                "error": str(exc),
            }

        return {
            "status": "ok",
            "provider": "openrouter",
            "model": model or "openrouter/free",
            "fallback": False,
            "proposed_markdown": proposed_markdown,
            "error": None,
        }

    return app


app = create_app()


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI parser for running the shell."""
    parser = argparse.ArgumentParser(
        prog="python -m desktop_shell",
        description="Launch the local Agentic Memory desktop shell.",
    )
    parser.add_argument("--host", default=ShellSettings().host)
    parser.add_argument("--port", type=int, default=ShellSettings().port)
    parser.add_argument("--backend-url", default=ShellSettings().backend_url)
    parser.add_argument("--backend-api-key", default=ShellSettings().backend_api_key)
    return parser


def run(argv: list[str] | None = None) -> None:
    """Run the shell server."""
    parser = build_parser()
    args = parser.parse_args(argv)

    # Rebuild settings from CLI args so the shell can be started without env vars.
    import os

    os_env = {
        "DESKTOP_SHELL_HOST": args.host,
        "DESKTOP_SHELL_PORT": str(args.port),
        "DESKTOP_SHELL_BACKEND_URL": args.backend_url,
        "DESKTOP_SHELL_API_KEY": args.backend_api_key,
    }
    for key, value in os_env.items():
        if value:
            os.environ[key] = value

    import uvicorn

    uvicorn.run("desktop_shell.app:app", host=args.host, port=args.port, reload=False)


if __name__ == "__main__":
    run()
