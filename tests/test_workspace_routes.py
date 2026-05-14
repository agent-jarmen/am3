"""Focused route tests for the workspace-canvas backend foundation.

These tests intentionally validate the first backend slice only:

- note CRUD basics
- board save/load
- manual selection ingest validation

They do not attempt to prove the future Neo4j graph projection yet. The current
goal is to lock the HTTP and storage contract before the frontend starts
depending on it.
"""

from __future__ import annotations

from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from am_server import dependencies
from am_server.app import create_app


def _auth_headers() -> dict[str, str]:
    """Return a valid API-key auth header for test requests."""

    return {"Authorization": "Bearer test-key-abc"}


def test_workspace_note_board_and_manual_ingest_flow(monkeypatch, tmp_path):
    """The first workspace slice should persist assets and require valid ingest selections."""

    monkeypatch.setenv("AM_SERVER_API_KEY", "test-key-abc")
    monkeypatch.setenv("NEO4J_URI", "bolt://localhost:7687")
    monkeypatch.setenv("NEO4J_USER", "neo4j")
    monkeypatch.setenv("NEO4J_PASSWORD", "test")
    monkeypatch.setenv("GEMINI_API_KEY", "fake-gemini")
    monkeypatch.setenv("GROQ_API_KEY", "fake-groq")
    monkeypatch.setenv("CODEMEMORY_PRODUCT_STATE", str(tmp_path / "product-state.json"))
    monkeypatch.setenv("AM_WORKSPACE_STORE_ROOT", str(tmp_path / "workspace-store"))
    monkeypatch.setenv("AM_WORKSPACE_VAULT_ROOT", str(tmp_path / "workspace-vaults"))
    monkeypatch.setenv("AM_SERVER_PUBLIC_MCP_API_KEY", "public-mcp-key")
    monkeypatch.setenv("AM_SERVER_INTERNAL_MCP_API_KEY", "internal-mcp-key")

    mock_pipeline = MagicMock()
    monkeypatch.setattr(
        "am_server.dependencies.ResearchIngestionPipeline",
        lambda *args, **kwargs: mock_pipeline,
    )

    mock_conversation_pipeline = MagicMock()
    mock_conversation_pipeline._temporal_bridge = MagicMock()
    mock_conversation_pipeline._temporal_bridge.is_available.return_value = False
    monkeypatch.setattr(
        "am_server.dependencies.ConversationIngestionPipeline",
        lambda *args, **kwargs: mock_conversation_pipeline,
    )

    dependencies.get_pipeline.cache_clear()
    dependencies.get_conversation_pipeline.cache_clear()
    dependencies.get_product_store.cache_clear()
    dependencies.get_workspace_store.cache_clear()

    app = create_app()
    with TestClient(app, raise_server_exceptions=False) as client:
        note_resp = client.post(
            "/workspace/notes",
            headers=_auth_headers(),
            json={
                "workspace_id": "default",
                "project_id": None,
                "title": "Canvas Seed Note",
                "body_markdown": "# Seed\n\nThis is a note.",
                "summary": "A note used to seed the canvas.",
                "tags": ["seed", "canvas"],
                "entity_hints": ["Canvas", "Graph"],
                "source": "user",
            },
        )
        assert note_resp.status_code == 200
        note = note_resp.json()["note"]
        assert note["title"] == "Canvas Seed Note"

        note_file = next((tmp_path / "workspace-vaults" / "default" / "notes").glob("*.md"))
        assert "# Seed" in note_file.read_text(encoding="utf-8")

        update_resp = client.put(
            f"/workspace/notes/{note['note_id']}",
            headers=_auth_headers(),
            json={
                "workspace_id": "default",
                "project_id": None,
                "title": "Canvas Seed Note",
                "body_markdown": "# Seed\n\nUpdated from the editor.",
                "summary": "A note used to seed the canvas.",
                "tags": ["seed", "canvas"],
                "entity_hints": ["Canvas", "Graph"],
                "source": "user",
            },
        )
        assert update_resp.status_code == 200
        assert "Updated from the editor." in update_resp.json()["note"]["body_markdown"]

        history_resp = client.get(
            f"/workspace/notes/{note['note_id']}/history",
            params={"workspace_id": "default"},
            headers=_auth_headers(),
        )
        assert history_resp.status_code == 200
        history = history_resp.json()["items"]
        assert len(history) >= 2

        revert_resp = client.post(
            f"/workspace/notes/{note['note_id']}/revert",
            headers=_auth_headers(),
            json={"workspace_id": "default", "revision": history[-1]["sha"]},
        )
        assert revert_resp.status_code == 200
        note = revert_resp.json()["note"]
        assert "# Seed" in note["body_markdown"]
        assert "Updated from the editor." not in note["body_markdown"]

        picker_resp = client.get("/workspace/notes/picker", headers=_auth_headers())
        assert picker_resp.status_code == 200
        assert picker_resp.json()["items"][0]["note_id"] == note["note_id"]

        board_resp = client.post(
            "/workspace/boards",
            headers=_auth_headers(),
            json={
                "workspace_id": "default",
                "project_id": None,
                "title": "Workspace Board",
                "description": "A board for note-backed canvas testing.",
                "tags": ["workspace"],
                "board_type": "knowledge_canvas",
                "board_state": "draft",
                "tldraw_document": {},
                "objects": [],
                "connectors": [],
            },
        )
        assert board_resp.status_code == 200
        board = board_resp.json()["board"]

        save_resp = client.put(
            f"/workspace/boards/{board['board_id']}",
            headers=_auth_headers(),
            json={
                "workspace_id": "default",
                "project_id": None,
                "title": "Workspace Board",
                "description": "A board for note-backed canvas testing.",
                "tags": ["workspace"],
                "board_type": "knowledge_canvas",
                "board_state": "working",
                "tldraw_document": {"shapes": {"note-1": {"type": "note_card"}}},
                "objects": [
                    {
                        "object_id": "note-1",
                        "board_id": board["board_id"],
                        "workspace_id": "default",
                        "project_id": None,
                        "object_type": "note_card",
                        "title": note["title"],
                        "summary": note["summary"],
                        "note_id": note["note_id"],
                        "asset_id": None,
                        "artifact_id": None,
                        "graph_entity_name": None,
                        "graph_source_id": None,
                        "tags": ["seed"],
                        "ingest_eligible": True,
                        "locked": False,
                        "created_at": note["created_at"],
                        "updated_at": note["updated_at"]
                    },
                    {
                        "object_id": "text-1",
                        "board_id": board["board_id"],
                        "workspace_id": "default",
                        "project_id": None,
                        "object_type": "text_card",
                        "title": "Working idea",
                        "summary": "A draft concept cluster",
                        "note_id": None,
                        "asset_id": None,
                        "artifact_id": None,
                        "graph_entity_name": None,
                        "graph_source_id": None,
                        "tags": ["draft"],
                        "ingest_eligible": True,
                        "locked": False,
                        "created_at": note["created_at"],
                        "updated_at": note["updated_at"]
                    }
                ],
                "connectors": [
                    {
                        "connector_id": "conn-1",
                        "board_id": board["board_id"],
                        "workspace_id": "default",
                        "project_id": None,
                        "from_object_id": "note-1",
                        "to_object_id": "text-1",
                        "connector_type": "directed",
                        "relation_intent": "supports",
                        "custom_label": None,
                        "user_authored_summary": "The note supports the working idea.",
                        "ingest_eligible": True,
                        "created_at": note["created_at"],
                        "updated_at": note["updated_at"]
                    }
                ]
            },
        )
        assert save_resp.status_code == 200
        saved_board = save_resp.json()["board"]
        assert saved_board["object_count"] == 2
        assert saved_board["connector_count"] == 1

        invalid_ingest_resp = client.post(
            f"/workspace/boards/{board['board_id']}/ingest-selection",
            headers=_auth_headers(),
            json={
                "workspace_id": "default",
                "project_id": None,
                "title": "Bad Selection",
                "ingest_type": "selection_snapshot",
                "summary": "Invalid object id should fail.",
                "tags": ["invalid"],
                "maturity": "working",
                "object_ids": ["missing-object"],
                "connector_ids": [],
                "entity_hints": []
            },
        )
        assert invalid_ingest_resp.status_code == 422

        ingest_resp = client.post(
            f"/workspace/boards/{board['board_id']}/ingest-selection",
            headers=_auth_headers(),
            json={
                "workspace_id": "default",
                "project_id": None,
                "title": "Concept Slice",
                "ingest_type": "concept_cluster",
                "summary": "A curated board selection for graph ingest.",
                "tags": ["concept", "manual-ingest"],
                "maturity": "finalized",
                "object_ids": ["note-1", "text-1"],
                "connector_ids": ["conn-1"],
                "entity_hints": ["Canvas", "Graph"]
            },
        )
        assert ingest_resp.status_code == 200
        ingest_body = ingest_resp.json()
        assert ingest_body["ingest_scope"] == "selection"
        assert ingest_body["object_count"] == 2
        assert ingest_body["connector_count"] == 1
        assert ingest_body["graph_status"] == "selection_ingested"

        board_graph_resp = client.get(
            f"/workspace/graph/board/{board['board_id']}",
            params={"workspace_id": "default"},
            headers=_auth_headers(),
        )
        assert board_graph_resp.status_code == 200
        board_graph = board_graph_resp.json()
        assert board_graph["seed"]["seed_type"] == "board"
        assert any(node["node_type"] == "note" for node in board_graph["nodes"])
        assert any(edge["relation_type"] == "USER_LINKED" for edge in board_graph["edges"])

        note_graph_resp = client.get(
            f"/workspace/graph/note/{note['note_id']}",
            params={"workspace_id": "default"},
            headers=_auth_headers(),
        )
        assert note_graph_resp.status_code == 200
        note_graph = note_graph_resp.json()
        assert note_graph["seed"]["seed_type"] == "note"
        assert any(node["node_type"] == "board" for node in note_graph["nodes"])

        graph_picker_resp = client.get(
            "/workspace/graph/picker",
            params={"q": "Concept", "workspace_id": "default"},
            headers=_auth_headers(),
        )
        assert graph_picker_resp.status_code == 200
        assert any(item["title"] == "Concept Slice" for item in graph_picker_resp.json()["items"])

        entity_graph_resp = client.get(
            "/workspace/graph/entity/Canvas",
            params={"workspace_id": "default"},
            headers=_auth_headers(),
        )
        assert entity_graph_resp.status_code == 200
        entity_graph = entity_graph_resp.json()
        assert entity_graph["seed"]["seed_type"] == "entity"
        assert any(node["node_type"] == "note" for node in entity_graph["nodes"])
