"""Local workspace routes for the desktop shell.

Workspace assets (notes, boards, canvas state) are persisted locally through
:class:`agentic_memory.workspace.store.WorkspaceStore` rather than proxied to a
remote backend. This keeps the workspace usable even when the backend is
unavailable or does not implement workspace routes (e.g. a lightweight Ladybug
Sprite).
"""

from __future__ import annotations

from fastapi import APIRouter, Body, HTTPException, Query

from agentic_memory.workspace import WorkspaceStore

router = APIRouter()


def get_workspace_store() -> WorkspaceStore:
    """Return a fresh WorkspaceStore instance."""
    return WorkspaceStore()


@router.get("/workspace/bootstrap")
def workspace_bootstrap(workspace_id: str = Query(default="default")) -> dict:
    store = get_workspace_store()
    return store.bootstrap_payload(workspace_id=workspace_id)


@router.get("/workspace/notes")
def workspace_notes(workspace_id: str = Query(default="default")) -> dict:
    store = get_workspace_store()
    return {"status": "ok", "notes": store.list_notes(workspace_id=workspace_id)}


@router.post("/workspace/notes")
def create_workspace_note(payload: dict = Body(...)) -> dict:
    store = get_workspace_store()
    note = store.create_note(
        workspace_id=payload.get("workspace_id", "default"),
        project_id=payload.get("project_id"),
        title=payload.get("title", ""),
        body_markdown=payload.get("body_markdown", ""),
        summary=payload.get("summary"),
        tags=payload.get("tags", []),
        entity_hints=payload.get("entity_hints", []),
        source=payload.get("source", "user"),
    )
    return {"status": "ok", "note": note}


@router.get("/workspace/notes/picker")
def workspace_note_picker(workspace_id: str = Query(default="default")) -> dict:
    store = get_workspace_store()
    return {"status": "ok", "items": store.note_picker(workspace_id=workspace_id)}


@router.get("/workspace/notes/{note_id}")
def get_workspace_note(
    note_id: str,
    workspace_id: str = Query(default="default"),
) -> dict:
    store = get_workspace_store()
    note = store.get_note(workspace_id=workspace_id, note_id=note_id)
    if note is None:
        raise HTTPException(status_code=404, detail="Workspace note not found.")
    return {"status": "ok", "note": note}


@router.get("/workspace/notes/{note_id}/history")
def workspace_note_history(
    note_id: str,
    workspace_id: str = Query(default="default"),
) -> dict:
    store = get_workspace_store()
    note = store.get_note(workspace_id=workspace_id, note_id=note_id)
    if note is None:
        raise HTTPException(status_code=404, detail="Workspace note not found.")
    return {"status": "ok", "items": store.note_history(workspace_id=workspace_id, note_id=note_id)}


@router.post("/workspace/notes/{note_id}/revert")
def revert_workspace_note(
    note_id: str,
    payload: dict = Body(...),
) -> dict:
    store = get_workspace_store()
    note = store.revert_note(
        workspace_id=payload.get("workspace_id", "default"),
        note_id=note_id,
        revision=payload.get("revision", ""),
    )
    if note is None:
        raise HTTPException(status_code=404, detail="Workspace note revision not found.")
    return {"status": "ok", "note": note}


@router.put("/workspace/notes/{note_id}")
def update_workspace_note(
    note_id: str,
    payload: dict = Body(...),
) -> dict:
    store = get_workspace_store()
    note = store.update_note(
        workspace_id=payload.get("workspace_id", "default"),
        note_id=note_id,
        title=payload.get("title", ""),
        body_markdown=payload.get("body_markdown", ""),
        summary=payload.get("summary"),
        tags=payload.get("tags", []),
        entity_hints=payload.get("entity_hints", []),
    )
    if note is None:
        raise HTTPException(status_code=404, detail="Workspace note not found.")
    return {"status": "ok", "note": note}


@router.get("/workspace/boards")
def workspace_boards(workspace_id: str = Query(default="default")) -> dict:
    store = get_workspace_store()
    boards = store.list_boards(workspace_id=workspace_id)
    # Strip objects/connectors from list view to match am-server contract
    for board in boards:
        board.pop("objects", None)
        board.pop("connectors", None)
    return {"status": "ok", "boards": boards}


@router.post("/workspace/boards")
def create_workspace_board(payload: dict = Body(...)) -> dict:
    store = get_workspace_store()
    board = store.create_board(
        workspace_id=payload.get("workspace_id", "default"),
        project_id=payload.get("project_id"),
        title=payload.get("title", ""),
        description=payload.get("description"),
        tags=payload.get("tags", []),
        board_type=payload.get("board_type", "canvas"),
    )
    return {"status": "ok", "board": board}


@router.get("/workspace/boards/{board_id}")
def get_workspace_board(
    board_id: str,
    workspace_id: str = Query(default="default"),
) -> dict:
    store = get_workspace_store()
    board = store.get_board(workspace_id=workspace_id, board_id=board_id)
    if board is None:
        raise HTTPException(status_code=404, detail="Workspace board not found.")
    return {
        "status": "ok",
        "board": board,
        "objects": board.get("objects", []),
        "connectors": board.get("connectors", []),
    }


@router.put("/workspace/boards/{board_id}")
def save_workspace_board(
    board_id: str,
    payload: dict = Body(...),
) -> dict:
    store = get_workspace_store()
    board = store.save_board(
        workspace_id=payload.get("workspace_id", "default"),
        board_id=board_id,
        title=payload.get("title", ""),
        description=payload.get("description"),
        tags=payload.get("tags", []),
        board_type=payload.get("board_type", "canvas"),
        board_state=payload.get("board_state", ""),
        tldraw_document=payload.get("tldraw_document", {}),
        objects=payload.get("objects", []),
        connectors=payload.get("connectors", []),
    )
    if board is None:
        raise HTTPException(status_code=404, detail="Workspace board not found.")
    return {"status": "ok", "board": board}


@router.post("/workspace/boards/{board_id}/ingest")
def ingest_workspace_board(
    board_id: str,
    payload: dict = Body(...),
) -> dict:
    store = get_workspace_store()
    receipt = store.ingest_board(
        workspace_id=payload.get("workspace_id", "default"),
        board_id=board_id,
        payload=payload,
    )
    if receipt is None:
        raise HTTPException(status_code=404, detail="Workspace board not found.")
    return receipt


@router.post("/workspace/boards/{board_id}/ingest-selection")
def ingest_workspace_board_selection(
    board_id: str,
    payload: dict = Body(...),
) -> dict:
    store = get_workspace_store()
    receipt, error_code = store.ingest_selection(
        workspace_id=payload.get("workspace_id", "default"),
        board_id=board_id,
        payload=payload,
    )
    if error_code == "board_not_found":
        raise HTTPException(status_code=404, detail="Workspace board not found.")
    if error_code == "invalid_object_ids":
        raise HTTPException(status_code=422, detail="Selection contains object ids not present on the board.")
    if error_code == "invalid_connector_ids":
        raise HTTPException(status_code=422, detail="Selection contains connector ids not present on the board.")
    return receipt


@router.get("/workspace/graph/picker")
def workspace_graph_picker(
    q: str = Query(..., min_length=1),
    workspace_id: str = Query(default="default"),
) -> dict:
    store = get_workspace_store()
    return {"status": "ok", "items": store.graph_picker(workspace_id=workspace_id, query=q)}


@router.get("/workspace/graph/board/{board_id}")
def workspace_board_graph(
    board_id: str,
    workspace_id: str = Query(default="default"),
) -> dict:
    store = get_workspace_store()
    graph = store.board_graph(workspace_id=workspace_id, board_id=board_id)
    if graph is None:
        raise HTTPException(status_code=404, detail="Workspace board not found.")
    return graph


@router.get("/workspace/graph/note/{note_id}")
def workspace_note_graph(
    note_id: str,
    workspace_id: str = Query(default="default"),
) -> dict:
    store = get_workspace_store()
    graph = store.note_graph(workspace_id=workspace_id, note_id=note_id)
    if graph is None:
        raise HTTPException(status_code=404, detail="Workspace note not found.")
    return graph


@router.get("/workspace/graph/entity/{entity_name}")
def workspace_entity_graph(
    entity_name: str,
    workspace_id: str = Query(default="default"),
) -> dict:
    store = get_workspace_store()
    return store.entity_graph(workspace_id=workspace_id, entity_name=entity_name)


@router.get("/workspace/graph/explore")
def workspace_explore_graph(
    workspace_id: str = Query(default="default"),
    limit: int = Query(default=150, ge=1, le=300),
    repo_id: str | None = Query(default=None),
    project_id: str | None = Query(default=None),
) -> dict:
    store = get_workspace_store()
    return store.explore_graph(
        workspace_id=workspace_id,
        limit=limit,
        repo_id=repo_id,
        project_id=project_id,
    )


@router.get("/workspace/graph/repos")
def workspace_graph_repos() -> dict:
    store = get_workspace_store()
    return {"status": "ok", "repos": store.list_repos()}


@router.get("/workspace/graph/projects")
def workspace_graph_projects() -> dict:
    store = get_workspace_store()
    return {"status": "ok", "projects": store.list_projects()}
