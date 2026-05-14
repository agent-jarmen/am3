"""Workspace API for the note-backed canvas foundation.

This router is the first backend slice for the planned workspace feature:

- notes are first-class documents
- boards are first-class canvas assets
- connectors are explicit stable links between board objects
- graph ingest is manual by default

The router currently focuses on contract stability rather than deep graph
projection. It uses the local :class:`agentic_memory.workspace.store.WorkspaceStore`
to persist canonical assets and ingest receipts so later waves can project them
into Neo4j without rewriting the HTTP surface.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from am_server.auth import require_auth
from am_server.dependencies import get_product_store, get_workspace_store
from am_server.models import (
    WorkspaceBoardDocumentResponseModel,
    WorkspaceBoardIngestRequestModel,
    WorkspaceBoardModel,
    WorkspaceBoardRequestModel,
    WorkspaceBoardSelectionIngestRequestModel,
    WorkspaceBootstrapResponseModel,
    WorkspaceGraphEdgeModel,
    WorkspaceGraphNodeModel,
    WorkspaceGraphPickerItemModel,
    WorkspaceGraphResponseModel,
    WorkspaceGraphSeedModel,
    WorkspaceIngestResponseModel,
    WorkspaceNoteDocumentModel,
    WorkspaceNoteHistoryItemModel,
    WorkspaceNotePickerItemModel,
    WorkspaceNoteRequestModel,
    WorkspaceNoteRevertRequestModel,
)
from agentic_memory.workspace import WorkspaceStore

router = APIRouter(dependencies=[Depends(require_auth)])


@router.get("/workspace/bootstrap")
async def workspace_bootstrap(
    workspace_id: str = Query(default="default"),
    store: WorkspaceStore = Depends(get_workspace_store),
) -> WorkspaceBootstrapResponseModel:
    """Return workspace identity and the current feature flag surface."""

    return WorkspaceBootstrapResponseModel(**store.bootstrap_payload(workspace_id=workspace_id))


@router.get("/workspace/notes")
async def workspace_notes(
    workspace_id: str = Query(default="default"),
    store: WorkspaceStore = Depends(get_workspace_store),
) -> dict[str, object]:
    """List workspace notes for the document picker and note browser."""

    notes = [WorkspaceNoteDocumentModel(**item) for item in store.list_notes(workspace_id=workspace_id)]
    return {"status": "ok", "notes": [note.model_dump() for note in notes]}


@router.post("/workspace/notes")
async def create_workspace_note(
    body: WorkspaceNoteRequestModel,
    store: WorkspaceStore = Depends(get_workspace_store),
) -> dict[str, object]:
    """Create one workspace note document."""

    note = store.create_note(
        workspace_id=body.workspace_id,
        project_id=body.project_id,
        title=body.title,
        body_markdown=body.body_markdown,
        summary=body.summary,
        tags=body.tags,
        entity_hints=body.entity_hints,
        source=body.source,
    )
    return {"status": "ok", "note": WorkspaceNoteDocumentModel(**note).model_dump()}


@router.get("/workspace/notes/picker")
async def workspace_note_picker(
    workspace_id: str = Query(default="default"),
    store: WorkspaceStore = Depends(get_workspace_store),
) -> dict[str, object]:
    """Return compact note rows for the future 'add page to canvas' flow."""

    items = [WorkspaceNotePickerItemModel(**item) for item in store.note_picker(workspace_id=workspace_id)]
    return {"status": "ok", "items": [item.model_dump() for item in items]}


@router.get("/workspace/notes/{note_id}")
async def get_workspace_note(
    note_id: str,
    workspace_id: str = Query(default="default"),
    store: WorkspaceStore = Depends(get_workspace_store),
) -> dict[str, object]:
    """Return one full note document."""

    note = store.get_note(workspace_id=workspace_id, note_id=note_id)
    if note is None:
        raise HTTPException(status_code=404, detail="Workspace note not found.")
    return {"status": "ok", "note": WorkspaceNoteDocumentModel(**note).model_dump()}


@router.get("/workspace/notes/{note_id}/history")
async def get_workspace_note_history(
    note_id: str,
    workspace_id: str = Query(default="default"),
    store: WorkspaceStore = Depends(get_workspace_store),
) -> dict[str, object]:
    """Return git history for one Markdown-backed workspace note."""

    note = store.get_note(workspace_id=workspace_id, note_id=note_id)
    if note is None:
        raise HTTPException(status_code=404, detail="Workspace note not found.")
    commits = [WorkspaceNoteHistoryItemModel(**item) for item in store.note_history(workspace_id=workspace_id, note_id=note_id)]
    return {"status": "ok", "items": [commit.model_dump() for commit in commits]}


@router.post("/workspace/notes/{note_id}/revert")
async def revert_workspace_note(
    note_id: str,
    body: WorkspaceNoteRevertRequestModel,
    store: WorkspaceStore = Depends(get_workspace_store),
) -> dict[str, object]:
    """Restore one workspace note from its local git-backed Markdown history."""

    note = store.revert_note(workspace_id=body.workspace_id, note_id=note_id, revision=body.revision)
    if note is None:
        raise HTTPException(status_code=404, detail="Workspace note revision not found.")
    return {"status": "ok", "note": WorkspaceNoteDocumentModel(**note).model_dump()}


@router.put("/workspace/notes/{note_id}")
async def update_workspace_note(
    note_id: str,
    body: WorkspaceNoteRequestModel,
    store: WorkspaceStore = Depends(get_workspace_store),
) -> dict[str, object]:
    """Update one full note document."""

    note = store.update_note(
        workspace_id=body.workspace_id,
        note_id=note_id,
        title=body.title,
        body_markdown=body.body_markdown,
        summary=body.summary,
        tags=body.tags,
        entity_hints=body.entity_hints,
    )
    if note is None:
        raise HTTPException(status_code=404, detail="Workspace note not found.")
    return {"status": "ok", "note": WorkspaceNoteDocumentModel(**note).model_dump()}


@router.get("/workspace/boards")
async def workspace_boards(
    workspace_id: str = Query(default="default"),
    store: WorkspaceStore = Depends(get_workspace_store),
) -> dict[str, object]:
    """List boards with their saved metadata."""

    boards = [WorkspaceBoardModel(**item) for item in store.list_boards(workspace_id=workspace_id)]
    return {"status": "ok", "boards": [board.model_dump(exclude={"objects", "connectors"}) for board in boards]}


@router.post("/workspace/boards")
async def create_workspace_board(
    body: WorkspaceBoardRequestModel,
    store: WorkspaceStore = Depends(get_workspace_store),
) -> dict[str, object]:
    """Create one new workspace board."""

    board = store.create_board(
        workspace_id=body.workspace_id,
        project_id=body.project_id,
        title=body.title,
        description=body.description,
        tags=body.tags,
        board_type=body.board_type,
    )
    return {"status": "ok", "board": WorkspaceBoardModel(**board).model_dump()}


@router.get("/workspace/boards/{board_id}")
async def get_workspace_board(
    board_id: str,
    workspace_id: str = Query(default="default"),
    store: WorkspaceStore = Depends(get_workspace_store),
) -> WorkspaceBoardDocumentResponseModel:
    """Return one full board document with objects and connectors."""

    board = store.get_board(workspace_id=workspace_id, board_id=board_id)
    if board is None:
        raise HTTPException(status_code=404, detail="Workspace board not found.")
    return WorkspaceBoardDocumentResponseModel(
        status="ok",
        board=WorkspaceBoardModel(**board),
        objects=list(board.get("objects", [])),
        connectors=list(board.get("connectors", [])),
    )


@router.put("/workspace/boards/{board_id}")
async def save_workspace_board(
    board_id: str,
    body: WorkspaceBoardRequestModel,
    store: WorkspaceStore = Depends(get_workspace_store),
) -> dict[str, object]:
    """Replace one board snapshot with the caller's saved state."""

    board = store.save_board(
        workspace_id=body.workspace_id,
        board_id=board_id,
        title=body.title,
        description=body.description,
        tags=body.tags,
        board_type=body.board_type,
        board_state=body.board_state,
        tldraw_document=body.tldraw_document,
        objects=[item.model_dump() for item in body.objects],
        connectors=[item.model_dump() for item in body.connectors],
    )
    if board is None:
        raise HTTPException(status_code=404, detail="Workspace board not found.")
    return {"status": "ok", "board": WorkspaceBoardModel(**board).model_dump()}


@router.post("/workspace/boards/{board_id}/ingest")
async def ingest_workspace_board(
    board_id: str,
    body: WorkspaceBoardIngestRequestModel,
    store: WorkspaceStore = Depends(get_workspace_store),
) -> WorkspaceIngestResponseModel:
    """Create a manual ingest receipt for a full board."""

    receipt = store.ingest_board(
        workspace_id=body.workspace_id,
        board_id=board_id,
        payload=body.model_dump(),
    )
    if receipt is None:
        raise HTTPException(status_code=404, detail="Workspace board not found.")
    get_product_store().record_event(
        event_type="workspace_board_ingested",
        actor="workspace",
        details={
            "workspace_id": body.workspace_id,
            "project_id": body.project_id,
            "board_id": board_id,
            "ingest_scope": "board",
        },
    )
    return WorkspaceIngestResponseModel(**receipt)


@router.post("/workspace/boards/{board_id}/ingest-selection")
async def ingest_workspace_board_selection(
    board_id: str,
    body: WorkspaceBoardSelectionIngestRequestModel,
    store: WorkspaceStore = Depends(get_workspace_store),
) -> WorkspaceIngestResponseModel:
    """Create a manual ingest receipt for a selected subset of board objects."""

    receipt, error_code = store.ingest_selection(
        workspace_id=body.workspace_id,
        board_id=board_id,
        payload=body.model_dump(),
    )
    if error_code == "board_not_found":
        raise HTTPException(status_code=404, detail="Workspace board not found.")
    if error_code == "invalid_object_ids":
        raise HTTPException(status_code=422, detail="Selection contains object ids not present on the board.")
    if error_code == "invalid_connector_ids":
        raise HTTPException(
            status_code=422,
            detail="Selection contains connector ids not present on the board.",
        )
    assert receipt is not None  # Defensive: covered by branches above.
    get_product_store().record_event(
        event_type="workspace_board_selection_ingested",
        actor="workspace",
        details={
            "workspace_id": body.workspace_id,
            "project_id": body.project_id,
            "board_id": board_id,
            "ingest_scope": "selection",
            "object_count": len(body.object_ids),
            "connector_count": len(body.connector_ids),
        },
    )
    return WorkspaceIngestResponseModel(**receipt)


@router.get("/workspace/graph/picker")
async def workspace_graph_picker(
    q: str = Query(..., min_length=1),
    workspace_id: str = Query(default="default"),
    store: WorkspaceStore = Depends(get_workspace_store),
) -> dict[str, object]:
    """Return lightweight graphable items that can be placed on the canvas."""

    items = [WorkspaceGraphPickerItemModel(**item) for item in store.graph_picker(workspace_id=workspace_id, query=q)]
    return {"status": "ok", "items": [item.model_dump() for item in items]}


@router.get("/workspace/graph/board/{board_id}")
async def workspace_board_graph(
    board_id: str,
    workspace_id: str = Query(default="default"),
    store: WorkspaceStore = Depends(get_workspace_store),
) -> WorkspaceGraphResponseModel:
    """Return the graph neighborhood centered on one board."""

    graph = store.board_graph(workspace_id=workspace_id, board_id=board_id)
    if graph is None:
        raise HTTPException(status_code=404, detail="Workspace board not found.")
    return WorkspaceGraphResponseModel(
        status=graph["status"],
        seed=WorkspaceGraphSeedModel(**graph["seed"]),
        nodes=[WorkspaceGraphNodeModel(**row) for row in graph["nodes"]],
        edges=[WorkspaceGraphEdgeModel(**row) for row in graph["edges"]],
    )


@router.get("/workspace/graph/note/{note_id}")
async def workspace_note_graph(
    note_id: str,
    workspace_id: str = Query(default="default"),
    store: WorkspaceStore = Depends(get_workspace_store),
) -> WorkspaceGraphResponseModel:
    """Return the graph neighborhood centered on one note."""

    graph = store.note_graph(workspace_id=workspace_id, note_id=note_id)
    if graph is None:
        raise HTTPException(status_code=404, detail="Workspace note not found.")
    return WorkspaceGraphResponseModel(
        status=graph["status"],
        seed=WorkspaceGraphSeedModel(**graph["seed"]),
        nodes=[WorkspaceGraphNodeModel(**row) for row in graph["nodes"]],
        edges=[WorkspaceGraphEdgeModel(**row) for row in graph["edges"]],
    )


@router.get("/workspace/graph/entity/{entity_name}")
async def workspace_entity_graph(
    entity_name: str,
    workspace_id: str = Query(default="default"),
    store: WorkspaceStore = Depends(get_workspace_store),
) -> WorkspaceGraphResponseModel:
    """Return a lightweight concept neighborhood for one entity name."""

    graph = store.entity_graph(workspace_id=workspace_id, entity_name=entity_name)
    return WorkspaceGraphResponseModel(
        status=graph["status"],
        seed=WorkspaceGraphSeedModel(**graph["seed"]),
        nodes=[WorkspaceGraphNodeModel(**row) for row in graph["nodes"]],
        edges=[WorkspaceGraphEdgeModel(**row) for row in graph["edges"]],
    )
