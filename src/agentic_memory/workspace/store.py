"""Local workspace asset store for notes, boards, connectors, and ingest records.

Why this file exists:

- The workspace-canvas feature needs a canonical asset layer that is separate
  from both ``ProductStateStore`` and the Neo4j memory graph.
- ``ProductStateStore`` is a control-plane store for integrations, events, and
  runtime health, not large board documents or note bodies.
- Neo4j should receive graph projections derived from curated workspace assets,
  not raw editing state.

This first implementation intentionally uses plain JSON files under a dedicated
workspace root so the HTTP contract can stabilize quickly. Once the API shape is
proven, the storage backend can evolve without forcing a route rewrite.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


DEFAULT_WORKSPACE_STORE_ENV_VARS = (
    "AGENTIC_MEMORY_WORKSPACE_STORE",
    "AM_WORKSPACE_STORE_ROOT",
)
DEFAULT_WORKSPACE_VAULT_ENV_VARS = (
    "AGENTIC_MEMORY_WORKSPACE_VAULT_ROOT",
    "AM_WORKSPACE_VAULT_ROOT",
)
DEFAULT_WORKSPACE_ROOT = Path.home() / ".agentic-memory" / "workspace-store"
DEFAULT_WORKSPACE_VAULT_ROOT = Path.home() / ".agentic-memory" / "workspace-vaults"
GIT_TIMEOUT_SECONDS = 20
_LOG = logging.getLogger(__name__)
_WINDOWS_ERROR_MODE_CONFIGURED = False


def _utc_now() -> str:
    """Return an ISO-8601 UTC timestamp string."""

    return datetime.now(timezone.utc).isoformat()


def _slugify(value: str) -> str:
    """Return a simple filesystem- and URL-friendly slug."""

    lowered = "".join(char.lower() if char.isalnum() else "-" for char in value.strip())
    collapsed = "-".join(part for part in lowered.split("-") if part)
    return collapsed or "untitled"


def _resolve_git_executable() -> str:
    """Return the Git executable used for workspace-vault history.

    Operators can pin a known-good Git binary with ``AM_WORKSPACE_GIT_EXE`` or
    ``AGENTIC_MEMORY_WORKSPACE_GIT_EXE``. If neither is set, we use the same
    ``PATH`` lookup a normal shell would use and finally fall back to ``git`` so
    subprocess reports a normal launch error.
    """

    for env_name in ("AGENTIC_MEMORY_WORKSPACE_GIT_EXE", "AM_WORKSPACE_GIT_EXE"):
        configured = os.environ.get(env_name)
        if configured:
            return configured
    return shutil.which("git") or "git"


def _configure_windows_subprocess_error_mode() -> None:
    """Ask Windows to report child-process hard errors through return codes.

    This is intentionally process-wide and idempotent. It prevents broken child
    executable launches from opening blocking OS dialog boxes in the local
    desktop shell while preserving normal captured stdout/stderr behavior.
    """

    global _WINDOWS_ERROR_MODE_CONFIGURED
    if _WINDOWS_ERROR_MODE_CONFIGURED or os.name != "nt":
        return

    try:
        import ctypes

        sem_failcriticalerrors = 0x0001
        sem_nogpfault_errorbox = 0x0002
        sem_noopenfileerrorbox = 0x8000
        ctypes.windll.kernel32.SetErrorMode(
            sem_failcriticalerrors | sem_nogpfault_errorbox | sem_noopenfileerrorbox,
        )
    except Exception as error:  # pragma: no cover - defensive Windows interop.
        _LOG.debug("Could not configure Windows subprocess error mode: %s", error)
    finally:
        _WINDOWS_ERROR_MODE_CONFIGURED = True


@dataclass(frozen=True)
class _WorkspacePaths:
    """Resolved paths for one workspace id.

    Attributes:
        root: Workspace root directory.
        notes_dir: Directory containing per-note JSON documents.
        vault_dir: Git-backed Markdown vault for this workspace.
        vault_notes_dir: Directory containing note Markdown files.
        boards_dir: Directory containing per-board JSON documents.
        ingests_dir: Directory containing manual ingest receipts.
    """

    root: Path
    notes_dir: Path
    vault_dir: Path
    vault_notes_dir: Path
    boards_dir: Path
    ingests_dir: Path


class WorkspaceStore:
    """Persist workspace assets on disk using one directory per workspace.

    The store owns canonical workspace assets only:

    - notes
    - boards
    - board objects
    - connectors
    - ingest receipts

    It deliberately does not attempt to write Neo4j projections itself yet.
    Manual ingest endpoints can use the stored data to build projection jobs in
    a later phase.
    """

    def __init__(self, root_path: str | Path | None = None) -> None:
        self.root_path = Path(root_path or self._resolve_root_path()).expanduser().resolve()
        self.root_path.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _resolve_root_path() -> Path:
        """Resolve the root directory for workspace asset storage."""

        for env_name in DEFAULT_WORKSPACE_STORE_ENV_VARS:
            raw = os.environ.get(env_name)
            if raw:
                return Path(raw)
        return DEFAULT_WORKSPACE_ROOT

    @staticmethod
    def _resolve_vault_root_path() -> Path:
        """Resolve the root directory for Obsidian-style workspace vaults.

        The application source repository should never become the user's note
        history. Each workspace instead owns a small local git repository full
        of Markdown files, which gives agents and users a safe revert boundary.
        """

        for env_name in DEFAULT_WORKSPACE_VAULT_ENV_VARS:
            raw = os.environ.get(env_name)
            if raw:
                return Path(raw)
        return DEFAULT_WORKSPACE_VAULT_ROOT

    def _workspace_paths(self, workspace_id: str) -> _WorkspacePaths:
        """Return all canonical paths for one workspace and create directories."""

        normalized_workspace_id = workspace_id.strip() or "default"
        root = self.root_path / normalized_workspace_id
        vault_dir = self._resolve_vault_root_path().expanduser().resolve() / normalized_workspace_id
        notes_dir = root / "notes"
        vault_notes_dir = vault_dir / "notes"
        boards_dir = root / "boards"
        ingests_dir = root / "ingests"
        for path in (root, notes_dir, vault_dir, vault_notes_dir, boards_dir, ingests_dir):
            path.mkdir(parents=True, exist_ok=True)
        return _WorkspacePaths(
            root=root,
            notes_dir=notes_dir,
            vault_dir=vault_dir,
            vault_notes_dir=vault_notes_dir,
            boards_dir=boards_dir,
            ingests_dir=ingests_dir,
        )

    @staticmethod
    def _read_json(path: Path) -> dict[str, Any]:
        """Read one JSON document from disk."""

        return json.loads(path.read_text(encoding="utf-8"))

    @staticmethod
    def _write_json(path: Path, payload: dict[str, Any]) -> None:
        """Write one JSON document atomically enough for local single-user use."""

        path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")

    @staticmethod
    def _encode_frontmatter_value(value: Any) -> str:
        """Encode one frontmatter value using JSON-compatible YAML syntax."""

        return json.dumps(value, ensure_ascii=False)

    @classmethod
    def _decode_frontmatter_value(cls, value: str) -> Any:
        """Decode one frontmatter value written by this store.

        The store writes JSON literals after each ``key:`` prefix. That keeps
        parsing dependency-free while still producing frontmatter that Obsidian
        and other Markdown tools can tolerate.
        """

        raw = value.strip()
        if not raw:
            return None
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return raw.strip('"')

    @classmethod
    def _split_markdown_frontmatter(cls, content: str) -> tuple[dict[str, Any], str]:
        """Return frontmatter metadata and body from a Markdown document."""

        if not content.startswith("---\n"):
            return {}, content
        _, remainder = content.split("---\n", 1)
        if "\n---\n" not in remainder:
            return {}, content
        raw_frontmatter, body = remainder.split("\n---\n", 1)
        metadata: dict[str, Any] = {}
        for line in raw_frontmatter.splitlines():
            if ":" not in line:
                continue
            key, value = line.split(":", 1)
            metadata[key.strip()] = cls._decode_frontmatter_value(value)
        return metadata, body.lstrip("\n")

    def _note_markdown_relative_path(self, note: dict[str, Any]) -> Path:
        """Return the vault-relative Markdown path for one note."""

        existing_path = note.get("markdown_path")
        if isinstance(existing_path, str) and existing_path:
            return Path(existing_path)
        return Path("notes") / f"{note.get('slug') or 'untitled'}--{note['note_id']}.md"

    def _note_markdown_path(self, paths: _WorkspacePaths, note: dict[str, Any]) -> Path:
        """Return the absolute Markdown file path for one note."""

        return paths.vault_dir / self._note_markdown_relative_path(note)

    def _write_note_markdown(self, paths: _WorkspacePaths, note: dict[str, Any]) -> dict[str, Any]:
        """Write a note's canonical Markdown file and update path metadata."""

        relative_path = Path("notes") / f"{note.get('slug') or 'untitled'}--{note['note_id']}.md"
        existing_relative = self._note_markdown_relative_path(note)
        existing_path = paths.vault_dir / existing_relative
        next_path = paths.vault_dir / relative_path
        if existing_path != next_path and existing_path.exists():
            existing_path.unlink()

        next_path.parent.mkdir(parents=True, exist_ok=True)
        note["markdown_path"] = relative_path.as_posix()
        frontmatter = {
            "note_id": note["note_id"],
            "workspace_id": note["workspace_id"],
            "project_id": note.get("project_id"),
            "title": note["title"],
            "summary": note.get("summary"),
            "tags": note.get("tags", []),
            "entity_hints": note.get("entity_hints", []),
            "source": note.get("source", "user"),
            "graph_status": note.get("graph_status", "not_ingested"),
        }
        frontmatter_lines = [
            f"{key}: {self._encode_frontmatter_value(value)}" for key, value in frontmatter.items()
        ]
        document = "---\n" + "\n".join(frontmatter_lines) + "\n---\n\n" + str(
            note.get("body_markdown") or ""
        ).rstrip() + "\n"
        next_path.write_text(document, encoding="utf-8")
        return note

    def _merge_note_markdown(self, paths: _WorkspacePaths, note: dict[str, Any]) -> dict[str, Any]:
        """Overlay the Markdown vault file onto a JSON note index record."""

        markdown_path = self._note_markdown_path(paths, note)
        if not markdown_path.exists():
            return note
        metadata, body = self._split_markdown_frontmatter(markdown_path.read_text(encoding="utf-8"))
        merged = dict(note)
        for key in ("title", "summary", "tags", "entity_hints", "source", "graph_status"):
            if key in metadata:
                merged[key] = metadata[key]
        merged["body_markdown"] = body.rstrip("\n")
        merged["markdown_path"] = self._note_markdown_relative_path(note).as_posix()
        return merged

    @staticmethod
    def _run_git(vault_dir: Path, args: list[str]) -> subprocess.CompletedProcess[str]:
        """Run one git command inside a workspace vault.

        The workspace vault uses Git as a local safety journal for Markdown
        notes. On Windows, a failing GUI-capable executable can otherwise raise
        a modal ``git.exe - Application Error`` dialog that blocks the desktop
        app. This runner resolves Git explicitly, suppresses inherited hard
        error popups, disables interactive prompts, and converts launch failures
        into normal ``CompletedProcess`` results that callers can handle.
        """

        _configure_windows_subprocess_error_mode()
        git_executable = _resolve_git_executable()
        command = [git_executable, *args]
        startupinfo = None
        creationflags = 0

        if os.name == "nt":
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            creationflags |= getattr(subprocess, "CREATE_NO_WINDOW", 0)

        env = os.environ.copy()
        env.setdefault("GIT_TERMINAL_PROMPT", "0")
        env.setdefault("GCM_INTERACTIVE", "never")

        try:
            return subprocess.run(
                command,
                cwd=vault_dir,
                text=True,
                capture_output=True,
                check=False,
                timeout=GIT_TIMEOUT_SECONDS,
                startupinfo=startupinfo,
                creationflags=creationflags,
                env=env,
            )
        except subprocess.TimeoutExpired as error:
            stderr = f"git timed out after {GIT_TIMEOUT_SECONDS}s: {' '.join(args)}"
            _LOG.warning("workspace vault %s", stderr)
            return subprocess.CompletedProcess(
                command,
                124,
                stdout=str(error.stdout or ""),
                stderr=stderr,
            )
        except OSError as error:
            stderr = f"git failed to start: {error}"
            _LOG.warning("workspace vault %s", stderr)
            return subprocess.CompletedProcess(command, 127, stdout="", stderr=stderr)

    def _ensure_vault_git(self, paths: _WorkspacePaths) -> None:
        """Create a local git repository for the workspace vault when needed."""

        if not (paths.vault_dir / ".git").exists():
            init = self._run_git(paths.vault_dir, ["init"])
            if init.returncode != 0:
                return
        self._run_git(paths.vault_dir, ["config", "user.name", "Agentic Memory Workspace"])
        self._run_git(paths.vault_dir, ["config", "user.email", "workspace@agentmemory.local"])

    def _commit_vault(self, paths: _WorkspacePaths, message: str) -> str | None:
        """Commit changed Markdown vault files and return the resulting revision.

        Git failures are intentionally non-fatal for normal browsing because the
        workspace should still load if git is unavailable. Revert/history routes
        surface missing git history more explicitly.
        """

        self._ensure_vault_git(paths)
        self._run_git(paths.vault_dir, ["add", "notes"])
        status = self._run_git(paths.vault_dir, ["status", "--porcelain"])
        if status.returncode != 0 or not status.stdout.strip():
            rev = self._run_git(paths.vault_dir, ["rev-parse", "HEAD"])
            return rev.stdout.strip() if rev.returncode == 0 else None
        commit = self._run_git(paths.vault_dir, ["commit", "-m", message])
        if commit.returncode != 0:
            return None
        rev = self._run_git(paths.vault_dir, ["rev-parse", "HEAD"])
        return rev.stdout.strip() if rev.returncode == 0 else None

    def bootstrap_payload(self, *, workspace_id: str = "default") -> dict[str, Any]:
        """Return the workspace bootstrap payload used by the first UI shell.

        Args:
            workspace_id: Requested workspace identifier. The initial backend
                keeps this simple and defaults to ``"default"``.

        Returns:
            Dict describing workspace identity and currently enabled features.
        """

        self._workspace_paths(workspace_id)
        return {
            "status": "ok",
            "workspace": {
                "workspace_id": workspace_id,
                "default_project_id": None,
                "features": {
                    "notes": True,
                    "boards": True,
                    "connectors": True,
                    "graph_view": True,
                    "manual_ingest": True,
                    "auto_ingest": False,
                },
            },
        }

    def list_notes(self, *, workspace_id: str) -> list[dict[str, Any]]:
        """Return note summaries sorted by update time descending."""

        paths = self._workspace_paths(workspace_id)
        notes: list[dict[str, Any]] = []
        for file_path in paths.notes_dir.glob("*.json"):
            note = self._read_json(file_path)
            notes.append(self._merge_note_markdown(paths, note))
        notes.sort(key=lambda item: str(item.get("updated_at") or ""), reverse=True)
        return notes

    def get_note(self, *, workspace_id: str, note_id: str) -> dict[str, Any] | None:
        """Return one full note or ``None`` when it does not exist."""

        path = self._workspace_paths(workspace_id).notes_dir / f"{note_id}.json"
        if not path.exists():
            return None
        return self._merge_note_markdown(self._workspace_paths(workspace_id), self._read_json(path))

    def create_note(
        self,
        *,
        workspace_id: str,
        project_id: str | None,
        title: str,
        body_markdown: str,
        summary: str | None,
        tags: list[str],
        entity_hints: list[str],
        source: str,
    ) -> dict[str, Any]:
        """Create and persist one new note."""

        now = _utc_now()
        note_id = str(uuid.uuid4())
        note = {
            "note_id": note_id,
            "workspace_id": workspace_id,
            "project_id": project_id,
            "slug": _slugify(title),
            "title": title,
            "body_markdown": body_markdown,
            "summary": summary,
            "tags": sorted({tag.strip() for tag in tags if tag.strip()}),
            "entity_hints": sorted({hint.strip() for hint in entity_hints if hint.strip()}),
            "source": source,
            "created_at": now,
            "updated_at": now,
            "archived_at": None,
            "graph_status": "not_ingested",
        }
        paths = self._workspace_paths(workspace_id)
        self._write_note_markdown(paths, note)
        note["git_revision"] = self._commit_vault(paths, f"Create note: {title}")
        self._write_json(self._workspace_paths(workspace_id).notes_dir / f"{note_id}.json", note)
        return note

    def update_note(
        self,
        *,
        workspace_id: str,
        note_id: str,
        title: str,
        body_markdown: str,
        summary: str | None,
        tags: list[str],
        entity_hints: list[str],
    ) -> dict[str, Any] | None:
        """Update an existing note and return the new payload."""

        existing = self.get_note(workspace_id=workspace_id, note_id=note_id)
        if existing is None:
            return None
        existing.update(
            {
                "title": title,
                "slug": _slugify(title),
                "body_markdown": body_markdown,
                "summary": summary,
                "tags": sorted({tag.strip() for tag in tags if tag.strip()}),
                "entity_hints": sorted({hint.strip() for hint in entity_hints if hint.strip()}),
                "updated_at": _utc_now(),
            }
        )
        paths = self._workspace_paths(workspace_id)
        self._write_note_markdown(paths, existing)
        existing["git_revision"] = self._commit_vault(paths, f"Update note: {title}")
        self._write_json(paths.notes_dir / f"{note_id}.json", existing)
        return existing

    def note_history(self, *, workspace_id: str, note_id: str) -> list[dict[str, Any]]:
        """Return git commits that changed one note's Markdown file."""

        paths = self._workspace_paths(workspace_id)
        note = self.get_note(workspace_id=workspace_id, note_id=note_id)
        if note is None:
            return []
        relative_path = self._note_markdown_relative_path(note).as_posix()
        self._ensure_vault_git(paths)
        log = self._run_git(
            paths.vault_dir,
            ["log", "--format=%H%x1f%ct%x1f%s", "--", relative_path],
        )
        if log.returncode != 0:
            return []
        commits: list[dict[str, Any]] = []
        for line in log.stdout.splitlines():
            parts = line.split("\x1f")
            if len(parts) != 3:
                continue
            sha, timestamp, subject = parts
            commits.append({"sha": sha, "timestamp": timestamp, "subject": subject})
        return commits

    def revert_note(
        self,
        *,
        workspace_id: str,
        note_id: str,
        revision: str,
    ) -> dict[str, Any] | None:
        """Restore one note body from a git revision and commit the restoration."""

        paths = self._workspace_paths(workspace_id)
        existing = self.get_note(workspace_id=workspace_id, note_id=note_id)
        if existing is None:
            return None
        relative_path = self._note_markdown_relative_path(existing).as_posix()
        show = self._run_git(paths.vault_dir, ["show", f"{revision}:{relative_path}"])
        if show.returncode != 0:
            return None
        metadata, body = self._split_markdown_frontmatter(show.stdout)
        existing.update(
            {
                "title": str(metadata.get("title") or existing.get("title") or "Untitled"),
                "summary": metadata.get("summary"),
                "tags": list(metadata.get("tags") or []),
                "entity_hints": list(metadata.get("entity_hints") or []),
                "body_markdown": body.rstrip("\n"),
                "updated_at": _utc_now(),
            }
        )
        self._write_note_markdown(paths, existing)
        existing["git_revision"] = self._commit_vault(paths, f"Revert note: {existing['title']}")
        self._write_json(paths.notes_dir / f"{note_id}.json", existing)
        return existing

    def note_picker(self, *, workspace_id: str) -> list[dict[str, Any]]:
        """Return compact note rows for the future 'add page to canvas' picker."""

        return [
            {
                "note_id": note["note_id"],
                "title": note["title"],
                "summary": note.get("summary"),
                "tags": note.get("tags", []),
            }
            for note in self.list_notes(workspace_id=workspace_id)
        ]

    def list_boards(self, *, workspace_id: str) -> list[dict[str, Any]]:
        """Return board metadata sorted by update time descending."""

        paths = self._workspace_paths(workspace_id)
        boards: list[dict[str, Any]] = []
        for file_path in paths.boards_dir.glob("*.json"):
            board = self._read_json(file_path)
            boards.append(board)
        boards.sort(key=lambda item: str(item.get("updated_at") or ""), reverse=True)
        return boards

    def get_board(self, *, workspace_id: str, board_id: str) -> dict[str, Any] | None:
        """Return one full board payload or ``None`` when missing."""

        path = self._workspace_paths(workspace_id).boards_dir / f"{board_id}.json"
        if not path.exists():
            return None
        return self._read_json(path)

    def create_board(
        self,
        *,
        workspace_id: str,
        project_id: str | None,
        title: str,
        description: str | None,
        tags: list[str],
        board_type: str,
    ) -> dict[str, Any]:
        """Create a new board with empty object and connector collections."""

        now = _utc_now()
        board_id = str(uuid.uuid4())
        board = {
            "board_id": board_id,
            "workspace_id": workspace_id,
            "project_id": project_id,
            "title": title,
            "description": description,
            "tags": sorted({tag.strip() for tag in tags if tag.strip()}),
            "board_type": board_type,
            "board_state": "draft",
            "tldraw_document": {},
            "objects": [],
            "connectors": [],
            "object_count": 0,
            "connector_count": 0,
            "created_at": now,
            "updated_at": now,
            "ingested_at": None,
            "graph_status": "not_ingested",
        }
        self._write_json(self._workspace_paths(workspace_id).boards_dir / f"{board_id}.json", board)
        return board

    def save_board(
        self,
        *,
        workspace_id: str,
        board_id: str,
        title: str,
        description: str | None,
        tags: list[str],
        board_type: str,
        board_state: str,
        tldraw_document: dict[str, Any],
        objects: list[dict[str, Any]],
        connectors: list[dict[str, Any]],
    ) -> dict[str, Any] | None:
        """Replace one board document with a caller-provided saved snapshot."""

        existing = self.get_board(workspace_id=workspace_id, board_id=board_id)
        if existing is None:
            return None
        normalized_objects = [dict(item) for item in objects]
        normalized_connectors = [dict(item) for item in connectors]
        existing.update(
            {
                "title": title,
                "description": description,
                "tags": sorted({tag.strip() for tag in tags if tag.strip()}),
                "board_type": board_type,
                "board_state": board_state,
                "tldraw_document": dict(tldraw_document),
                "objects": normalized_objects,
                "connectors": normalized_connectors,
                "object_count": len(normalized_objects),
                "connector_count": len(normalized_connectors),
                "updated_at": _utc_now(),
            }
        )
        self._write_json(self._workspace_paths(workspace_id).boards_dir / f"{board_id}.json", existing)
        return existing

    def graph_picker(self, *, workspace_id: str, query: str) -> list[dict[str, Any]]:
        """Return lightweight graphable items for the future 'add graph result' picker.

        The first implementation stays intentionally simple: it searches stored
        notes and prior ingest receipts, which gives the UI a stable contract
        before the full Neo4j-backed picker lands.
        """

        lowered_query = query.strip().lower()
        if not lowered_query:
            return []
        rows: list[dict[str, Any]] = []
        for note in self.list_notes(workspace_id=workspace_id):
            haystack = " ".join(
                [
                    str(note.get("title") or ""),
                    str(note.get("summary") or ""),
                    " ".join(note.get("tags", [])),
                ]
            ).lower()
            if lowered_query in haystack:
                rows.append(
                    {
                        "item_type": "note",
                        "entity_name": None,
                        "source_id": note["note_id"],
                        "title": note["title"],
                        "summary": note.get("summary"),
                        "relation_count": None,
                    }
                )
        for file_path in self._workspace_paths(workspace_id).ingests_dir.glob("*.json"):
            ingest = self._read_json(file_path)
            haystack = " ".join(
                [
                    str(ingest.get("title") or ""),
                    str(ingest.get("summary") or ""),
                    " ".join(ingest.get("tags", [])),
                ]
            ).lower()
            if lowered_query in haystack:
                rows.append(
                    {
                        "item_type": "artifact",
                        "entity_name": None,
                        "source_id": ingest["ingest_id"],
                        "title": ingest["title"],
                        "summary": ingest.get("summary"),
                        "relation_count": int(ingest.get("relation_count") or 0),
                    }
                )
        return rows[:20]

    @staticmethod
    def _get_ladybug_store() -> Any | None:
        """Return a LadybugGraphStore instance when the backend is Ladybug and local DB is available.

        This keeps WorkspaceStore usable even when Ladybug is not configured.
        """

        try:
            from agentic_memory.ladybug.backend import LadybugGraphStore
            return LadybugGraphStore()
        except Exception:
            return None

    @staticmethod
    def _graph_node(
        *,
        node_id: str,
        node_type: str,
        title: str,
        subtitle: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Build one graph node record."""

        return {
            "node_id": node_id,
            "node_type": node_type,
            "title": title,
            "subtitle": subtitle,
            "metadata": metadata or {},
        }

    @staticmethod
    def _graph_edge(
        *,
        edge_id: str,
        from_node_id: str,
        to_node_id: str,
        relation_type: str,
        label: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Build one graph edge record."""

        return {
            "edge_id": edge_id,
            "from_node_id": from_node_id,
            "to_node_id": to_node_id,
            "relation_type": relation_type,
            "label": label,
            "metadata": metadata or {},
        }

    @staticmethod
    def _ladybug_keywords(query_terms: list[str]) -> list[str]:
        """Extract short, searchable keywords from query terms for Ladybug CONTAINS.

        Long phrases time out on large Ladybug databases, so we keep only
        individual words that are likely to match entity names.
        """

        stop_words = {"the", "and", "for", "with", "from", "that", "this", "note", "board"}
        keywords: list[str] = []
        for term in query_terms:
            for word in term.lower().split():
                word = word.strip(".,;:!?()-_[]{}\\/")
                if len(word) >= 3 and word not in stop_words:
                    keywords.append(word)
        # Deduplicate while preserving order
        seen: set[str] = set()
        result: list[str] = []
        for kw in keywords:
            if kw not in seen:
                seen.add(kw)
                result.append(kw)
        return result[:3]  # cap at 3 keywords to keep queries fast

    def _enrich_with_ladybug_entities(
        self,
        *,
        nodes: list[dict[str, Any]],
        edges: list[dict[str, Any]],
        seen_node_ids: set[str],
        query_terms: list[str],
        limit: int = 20,
    ) -> None:
        """Append Ladybug memory entities matching *query_terms* to the graph in-place.

        Uses targeted Cypher queries with short keywords and a 5-second timeout
        so large Ladybug databases stay responsive.
        """

        try:
            from agentic_memory.ladybug.backend import LadybugGraphStore
            ladybug = LadybugGraphStore(timeout_seconds=5)
        except Exception:
            return

        try:
            keywords = self._ladybug_keywords(query_terms)
            if not keywords:
                return

            contains_clauses = []
            for kw in keywords:
                safe_kw = kw.replace('"', '\\"').replace("\\", "\\\\")
                contains_clauses.append(f'n.name CONTAINS "{safe_kw}"')
            where_clause = " OR ".join(contains_clauses)

            # Note: we intentionally do NOT select properties_json because it is
            # a very large column that causes Ladybug CLI timeouts on this DB.
            entity_rows = ladybug.query_csv(
                f'MATCH (n:GraphNode) WHERE n.primary_label = "MemoryEntity" AND ({where_clause}) RETURN n.name AS name LIMIT {limit};'
            )

            matched: dict[str, dict[str, Any]] = {}
            for row in entity_rows:
                name = str(row.get("name") or "").strip()
                if not name:
                    continue
                matched[name] = {
                    "name": name,
                    "entity_type": "MemoryEntity",
                    "observations": [],
                    "repo_id": "",
                    "project_id": "",
                }

            if not matched:
                return

            for ent in matched.values():
                node_id = f"ladybug-entity:{ent['name']}"
                if node_id in seen_node_ids:
                    continue
                nodes.append(
                    self._graph_node(
                        node_id=node_id,
                        node_type="memory_entity",
                        title=ent["name"],
                        subtitle=ent["entity_type"],
                        metadata={
                            "observations": ent["observations"],
                            "repo_id": ent["repo_id"],
                            "project_id": ent["project_id"],
                        },
                    )
                )
                seen_node_ids.add(node_id)

            safe_names = [name.replace('"', '\\"').replace("\\", "\\\\") for name in matched]
            if safe_names:
                name_list = ", ".join([f'"{n}"' for n in safe_names])
                rel_rows = ladybug.query_csv(
                    f'MATCH (source:GraphNode)-[r:GraphRel]->(target:GraphNode) WHERE source.primary_label = "MemoryEntity" AND target.primary_label = "MemoryEntity" AND source.name IN [{name_list}] AND target.name IN [{name_list}] RETURN source.name AS source, target.name AS target, r.rel_type AS type LIMIT {limit * 2};'
                )
                for rel in rel_rows:
                    source = str(rel.get("source") or "").strip()
                    target = str(rel.get("target") or "").strip()
                    if source not in matched or target not in matched:
                        continue
                    source_id = f"ladybug-entity:{source}"
                    target_id = f"ladybug-entity:{target}"
                    edges.append(
                        self._graph_edge(
                            edge_id=f"ladybug-rel:{source}:{target}",
                            from_node_id=source_id,
                            to_node_id=target_id,
                            relation_type=str(rel.get("type") or "RELATES_TO"),
                        )
                    )
        except Exception as exc:
            logging.getLogger(__name__).warning(
                "Ladybug enrichment failed: %s", exc, exc_info=True
            )

    def board_graph(self, *, workspace_id: str, board_id: str) -> dict[str, Any] | None:
        """Return a graph neighborhood centered on one board.

        Local board structure is enriched with Ladybug memory entities when the
        Ladybug backend is available.
        """

        board = self.get_board(workspace_id=workspace_id, board_id=board_id)
        if board is None:
            return None

        nodes: list[dict[str, Any]] = [
            self._graph_node(
                node_id=f"board:{board_id}",
                node_type="board",
                title=str(board.get("title") or board_id),
                subtitle=str(board.get("board_type") or "board"),
                metadata={
                    "workspace_id": workspace_id,
                    "board_id": board_id,
                    "graph_status": board.get("graph_status"),
                },
            )
        ]
        edges: list[dict[str, Any]] = []
        seen_node_ids = {f"board:{board_id}"}

        for obj in board.get("objects", []):
            object_id = str(obj.get("object_id") or "")
            if not object_id:
                continue
            object_node_id = f"object:{object_id}"
            if object_node_id not in seen_node_ids:
                nodes.append(
                    self._graph_node(
                        node_id=object_node_id,
                        node_type="object",
                        title=str(obj.get("title") or object_id),
                        subtitle=str(obj.get("object_type") or "object"),
                        metadata={
                            "board_id": board_id,
                            "object_id": object_id,
                            "object_type": obj.get("object_type"),
                            "note_id": obj.get("note_id"),
                        },
                    )
                )
                seen_node_ids.add(object_node_id)
            edges.append(
                self._graph_edge(
                    edge_id=f"board-has-object:{board_id}:{object_id}",
                    from_node_id=f"board:{board_id}",
                    to_node_id=object_node_id,
                    relation_type="BOARD_HAS_OBJECT",
                )
            )

            note_id = obj.get("note_id")
            if isinstance(note_id, str) and note_id.strip():
                note = self.get_note(workspace_id=workspace_id, note_id=note_id)
                note_node_id = f"note:{note_id}"
                if note_node_id not in seen_node_ids:
                    nodes.append(
                        self._graph_node(
                            node_id=note_node_id,
                            node_type="note",
                            title=str((note or {}).get("title") or note_id),
                            subtitle="document",
                            metadata={
                                "note_id": note_id,
                                "summary": (note or {}).get("summary"),
                            },
                        )
                    )
                    seen_node_ids.add(note_node_id)
                edges.append(
                    self._graph_edge(
                        edge_id=f"object-ref-note:{object_id}:{note_id}",
                        from_node_id=object_node_id,
                        to_node_id=note_node_id,
                        relation_type="OBJECT_REFERENCES_NOTE",
                    )
                )

        for connector in board.get("connectors", []):
            connector_id = str(connector.get("connector_id") or "")
            from_object_id = str(connector.get("from_object_id") or "")
            to_object_id = str(connector.get("to_object_id") or "")
            if not connector_id or not from_object_id or not to_object_id:
                continue
            edges.append(
                self._graph_edge(
                    edge_id=f"connector:{connector_id}",
                    from_node_id=f"object:{from_object_id}",
                    to_node_id=f"object:{to_object_id}",
                    relation_type="USER_LINKED",
                    label=str(connector.get("relation_intent") or "related_to"),
                    metadata={
                        "connector_id": connector_id,
                        "connector_type": connector.get("connector_type"),
                        "relation_intent": connector.get("relation_intent"),
                        "custom_label": connector.get("custom_label"),
                        "user_authored_summary": connector.get("user_authored_summary"),
                    },
                )
            )

        # Enrich with Ladybug memory entities related to the board title
        self._enrich_with_ladybug_entities(
            nodes=nodes,
            edges=edges,
            seen_node_ids=seen_node_ids,
            query_terms=[str(board.get("title") or "")],
            limit=10,
        )

        return {
            "status": "ok",
            "seed": {
                "seed_type": "board",
                "seed_id": board_id,
                "title": str(board.get("title") or board_id),
            },
            "nodes": nodes,
            "edges": edges,
        }

    def note_graph(self, *, workspace_id: str, note_id: str) -> dict[str, Any] | None:
        """Return a graph neighborhood centered on one note."""

        note = self.get_note(workspace_id=workspace_id, note_id=note_id)
        if note is None:
            return None

        note_node_id = f"note:{note_id}"
        nodes: list[dict[str, Any]] = [
            self._graph_node(
                node_id=note_node_id,
                node_type="note",
                title=str(note.get("title") or note_id),
                subtitle="document",
                metadata={
                    "note_id": note_id,
                    "summary": note.get("summary"),
                    "tags": note.get("tags", []),
                },
            )
        ]
        edges: list[dict[str, Any]] = []
        seen_node_ids = {note_node_id}

        for board in self.list_boards(workspace_id=workspace_id):
            board_id = str(board.get("board_id") or "")
            for obj in board.get("objects", []):
                if obj.get("note_id") != note_id:
                    continue
                board_node_id = f"board:{board_id}"
                if board_node_id not in seen_node_ids:
                    nodes.append(
                        self._graph_node(
                            node_id=board_node_id,
                            node_type="board",
                            title=str(board.get("title") or board_id),
                            subtitle=str(board.get("board_type") or "board"),
                            metadata={
                                "board_id": board_id,
                                "graph_status": board.get("graph_status"),
                            },
                        )
                    )
                    seen_node_ids.add(board_node_id)
                object_id = str(obj.get("object_id") or "")
                object_node_id = f"object:{object_id}"
                if object_id and object_node_id not in seen_node_ids:
                    nodes.append(
                        self._graph_node(
                            node_id=object_node_id,
                            node_type="object",
                            title=str(obj.get("title") or object_id),
                            subtitle=str(obj.get("object_type") or "object"),
                            metadata={
                                "board_id": board_id,
                                "object_id": object_id,
                            },
                        )
                    )
                    seen_node_ids.add(object_node_id)
                if object_id:
                    edges.append(
                        self._graph_edge(
                            edge_id=f"board-has-object:{board_id}:{object_id}",
                            from_node_id=board_node_id,
                            to_node_id=object_node_id,
                            relation_type="BOARD_HAS_OBJECT",
                        )
                    )
                    edges.append(
                        self._graph_edge(
                            edge_id=f"object-ref-note:{object_id}:{note_id}",
                            from_node_id=object_node_id,
                            to_node_id=note_node_id,
                            relation_type="OBJECT_REFERENCES_NOTE",
                        )
                    )

        # Enrich with Ladybug memory entities related to the note title/content
        self._enrich_with_ladybug_entities(
            nodes=nodes,
            edges=edges,
            seen_node_ids=seen_node_ids,
            query_terms=[
                str(note.get("title") or ""),
                str(note.get("summary") or ""),
            ],
            limit=10,
        )

        return {
            "status": "ok",
            "seed": {
                "seed_type": "note",
                "seed_id": note_id,
                "title": str(note.get("title") or note_id),
            },
            "nodes": nodes,
            "edges": edges,
        }

    def entity_graph(self, *, workspace_id: str, entity_name: str) -> dict[str, Any]:
        """Return a concept neighborhood from LadybugDB memory graph when available.

        Falls back to local note/ingest search if Ladybug is not configured or the
        query produces no matches.
        """

        normalized_entity = entity_name.strip()
        lowered_entity = normalized_entity.lower()
        nodes: list[dict[str, Any]] = [
            self._graph_node(
                node_id=f"entity:{normalized_entity}",
                node_type="entity",
                title=normalized_entity,
                subtitle="concept",
            )
        ]
        edges: list[dict[str, Any]] = []
        seen_node_ids: set[str] = {f"entity:{normalized_entity}"}

        # Primary path: query LadybugDB memory graph for real entities
        ladybug = self._get_ladybug_store()
        if ladybug is not None:
            try:
                safe_entity = lowered_entity.replace('"', '\\"').replace("\\", "\\\\")
                entity_rows = ladybug.query_csv(
                    f'MATCH (n:GraphNode) WHERE n.primary_label = "MemoryEntity" AND n.name CONTAINS "{safe_entity}" RETURN n.name AS name LIMIT 50;'
                )

                matched_entities: list[dict[str, Any]] = []
                for row in entity_rows:
                    name = str(row.get("name") or "").strip()
                    if not name:
                        continue
                    matched_entities.append({
                        "name": name,
                        "entity_type": "MemoryEntity",
                        "observations": [],
                        "repo_id": "",
                        "project_id": "",
                    })

                if matched_entities:
                    # Replace the stub seed node with the first matched entity
                    nodes[0] = self._graph_node(
                        node_id=f"ladybug-entity:{matched_entities[0]['name']}",
                        node_type="memory_entity",
                        title=matched_entities[0]["name"],
                        subtitle=matched_entities[0]["entity_type"],
                        metadata={
                            "observations": matched_entities[0]["observations"],
                            "repo_id": matched_entities[0]["repo_id"],
                            "project_id": matched_entities[0]["project_id"],
                        },
                    )
                    seen_node_ids = {nodes[0]["node_id"]}

                    for ent in matched_entities:
                        node_id = f"ladybug-entity:{ent['name']}"
                        if node_id in seen_node_ids:
                            continue
                        nodes.append(
                            self._graph_node(
                                node_id=node_id,
                                node_type="memory_entity",
                                title=ent["name"],
                                subtitle=ent["entity_type"],
                                metadata={
                                    "observations": ent["observations"],
                                    "repo_id": ent["repo_id"],
                                    "project_id": ent["project_id"],
                                },
                            )
                        )
                        seen_node_ids.add(node_id)

                    # Find relations between matched entities
                    safe_names = [e["name"].replace('"', '\\"').replace("\\", "\\\\") for e in matched_entities]
                    if safe_names:
                        name_list = ", ".join([f'"{n}"' for n in safe_names])
                        rel_rows = ladybug.query_csv(
                            f'MATCH (source:GraphNode)-[r:GraphRel]->(target:GraphNode) WHERE source.primary_label = "MemoryEntity" AND target.primary_label = "MemoryEntity" AND source.name IN [{name_list}] AND target.name IN [{name_list}] RETURN source.name AS source, target.name AS target, r.rel_type AS type LIMIT 50;'
                        )
                        for rel in rel_rows:
                            source = str(rel.get("source") or "").strip()
                            target = str(rel.get("target") or "").strip()
                            source_id = f"ladybug-entity:{source}"
                            target_id = f"ladybug-entity:{target}"
                            if source_id in seen_node_ids and target_id in seen_node_ids:
                                edges.append(
                                    self._graph_edge(
                                        edge_id=f"ladybug-rel:{source}:{target}",
                                        from_node_id=source_id,
                                        to_node_id=target_id,
                                        relation_type=str(rel.get("type") or "RELATES_TO"),
                                    )
                                )

                    return {
                        "status": "ok",
                        "seed": {
                            "seed_type": "entity",
                            "seed_id": normalized_entity,
                            "title": matched_entities[0]["name"],
                        },
                        "nodes": nodes,
                        "edges": edges,
                    }
            except Exception as exc:
                logging.getLogger(__name__).warning(
                    "Ladybug entity_graph query failed: %s", exc, exc_info=True
                )

        # Fallback: local note/ingest search
        for note in self.list_notes(workspace_id=workspace_id):
            haystack = " ".join(
                [
                    str(note.get("title") or ""),
                    str(note.get("summary") or ""),
                    str(note.get("body_markdown") or ""),
                    " ".join(note.get("entity_hints", [])),
                ]
            ).lower()
            if lowered_entity not in haystack:
                continue
            note_id = str(note.get("note_id") or "")
            if not note_id:
                continue
            nodes.append(
                self._graph_node(
                    node_id=f"note:{note_id}",
                    node_type="note",
                    title=str(note.get("title") or note_id),
                    subtitle="document",
                    metadata={"note_id": note_id},
                )
            )
            edges.append(
                self._graph_edge(
                    edge_id=f"entity-note:{normalized_entity}:{note_id}",
                    from_node_id=f"entity:{normalized_entity}",
                    to_node_id=f"note:{note_id}",
                    relation_type="MENTIONED_IN",
                )
            )

        for file_path in self._workspace_paths(workspace_id).ingests_dir.glob("*.json"):
            ingest = self._read_json(file_path)
            haystack = " ".join(
                [
                    str(ingest.get("title") or ""),
                    str(ingest.get("summary") or ""),
                    " ".join(ingest.get("tags", [])),
                ]
            ).lower()
            if lowered_entity not in haystack:
                continue
            ingest_id = str(ingest.get("ingest_id") or "")
            if not ingest_id:
                continue
            nodes.append(
                self._graph_node(
                    node_id=f"artifact:{ingest_id}",
                    node_type="artifact",
                    title=str(ingest.get("title") or ingest_id),
                    subtitle="manual_ingest",
                    metadata={"ingest_id": ingest_id},
                )
            )
            edges.append(
                self._graph_edge(
                    edge_id=f"entity-artifact:{normalized_entity}:{ingest_id}",
                    from_node_id=f"entity:{normalized_entity}",
                    to_node_id=f"artifact:{ingest_id}",
                    relation_type="MENTIONED_IN",
                )
            )

        return {
            "status": "ok",
            "seed": {
                "seed_type": "entity",
                "seed_id": normalized_entity,
                "title": normalized_entity,
            },
            "nodes": nodes,
            "edges": edges,
        }

    def _ladybug_escape_id(self, value: str) -> str:
        return value.replace('"', '\\"').replace("\\", "\\\\")

    def list_repos(self) -> list[dict[str, Any]]:
        """Return distinct repos from LadybugDB ordered by node count."""
        ladybug = self._get_ladybug_store()
        if ladybug is None:
            return []
        try:
            rows = ladybug.query_csv(
                """MATCH (n:GraphNode)
WHERE n.repo_id IS NOT NULL
RETURN n.repo_id AS repo_id, count(n) AS count
ORDER BY count DESC
LIMIT 50;"""
            )
            return [
                {"repo_id": str(r.get("repo_id") or "").strip(), "count": int(r.get("count") or 0)}
                for r in rows
                if str(r.get("repo_id") or "").strip()
            ]
        except Exception as exc:
            logging.getLogger(__name__).warning("Ladybug list_repos failed: %s", exc, exc_info=True)
            return []

    def list_projects(self) -> list[dict[str, Any]]:
        """Return distinct projects from LadybugDB ordered by node count."""
        ladybug = self._get_ladybug_store()
        if ladybug is None:
            return []
        try:
            rows = ladybug.query_csv(
                """MATCH (n:GraphNode)
WHERE n.project_id IS NOT NULL AND n.project_id <> ''
RETURN n.project_id AS project_id, count(n) AS count
ORDER BY count DESC
LIMIT 50;"""
            )
            return [
                {"project_id": str(r.get("project_id") or "").strip(), "count": int(r.get("count") or 0)}
                for r in rows
                if str(r.get("project_id") or "").strip()
            ]
        except Exception as exc:
            logging.getLogger(__name__).warning("Ladybug list_projects failed: %s", exc, exc_info=True)
            return []

    def explore_graph(
        self,
        *,
        workspace_id: str,
        limit: int = 150,
        repo_id: str | None = None,
        project_id: str | None = None,
    ) -> dict[str, Any]:
        """Return a random sample of LadybugDB nodes and their relationships.

        This is the "discovery" view — every page load shows a different slice
        of the memory graph so users can browse and explore.

        When *repo_id* or *project_id* is provided, the sample is scoped to
        that boundary, which usually yields much denser, more meaningful
        subgraphs.
        """

        nodes: list[dict[str, Any]] = []
        edges: list[dict[str, Any]] = []
        seen_node_ids: set[str] = set()

        # Build scope filter for Cypher
        scope_clauses: list[str] = []
        if repo_id:
            safe_repo = self._ladybug_escape_id(repo_id)
            scope_clauses.append(f'n.repo_id = "{safe_repo}"')
        if project_id:
            safe_project = self._ladybug_escape_id(project_id)
            scope_clauses.append(f'n.project_id = "{safe_project}"')
        scope_match = ""
        if scope_clauses:
            scope_match = "WHERE " + " AND ".join(scope_clauses)

        ladybug = self._get_ladybug_store()
        if ladybug is not None:
            try:
                safe_limit = max(1, min(int(limit), 300))

                # Relationship-first sampling WITH optional scope filter.
                # We apply the scope to source nodes so the sample stays
                # inside the chosen boundary.
                if scope_match:
                    rel_rows = ladybug.query_csv(
                        f"""MATCH (source:GraphNode)-[r:GraphRel]->(target:GraphNode)
{scope_match.replace('n.', 'source.')}
RETURN source.node_id AS source_id,
       target.node_id AS target_id,
       r.rel_type AS type
LIMIT {safe_limit};"""
                    )
                else:
                    rel_rows = ladybug.query_csv(
                        f"""MATCH (source:GraphNode)-[r:GraphRel]->(target:GraphNode)
RETURN source.node_id AS source_id,
       target.node_id AS target_id,
       r.rel_type AS type
LIMIT {safe_limit};"""
                    )

                endpoint_ids: set[str] = set()
                raw_edges: list[dict[str, str]] = []
                for rel in rel_rows:
                    source_id = str(rel.get("source_id") or "").strip()
                    target_id = str(rel.get("target_id") or "").strip()
                    rel_type = str(rel.get("type") or "").strip()
                    if not source_id or not target_id:
                        continue
                    endpoint_ids.add(source_id)
                    endpoint_ids.add(target_id)
                    raw_edges.append({"source": source_id, "target": target_id, "type": rel_type})

                if endpoint_ids:
                    safe_ids = [self._ladybug_escape_id(nid) for nid in endpoint_ids]
                    id_list = ", ".join([f'"{nid}"' for nid in safe_ids])

                    # Fetch full node data for endpoints
                    node_rows = ladybug.query_csv(
                        f"""MATCH (n:GraphNode)
WHERE n.node_id IN [{id_list}]
RETURN n.node_id AS node_id,
       n.primary_label AS primary_label,
       n.name AS name,
       n.path AS path,
       n.qualified_name AS qualified_name,
       n.repo_id AS repo_id,
       n.project_id AS project_id,
       n.text AS text;"""
                    )

                    for row in node_rows:
                        node_id = str(row.get("node_id") or "").strip()
                        primary_label = str(row.get("primary_label") or "").strip()
                        name = str(row.get("name") or "").strip()
                        if not node_id:
                            continue
                        graph_node_id = f"ladybug:{node_id}"
                        if graph_node_id in seen_node_ids:
                            continue
                        nodes.append(
                            self._graph_node(
                                node_id=graph_node_id,
                                node_type=primary_label.lower() or "entity",
                                title=name or node_id,
                                subtitle=primary_label,
                                metadata={
                                    "path": str(row.get("path") or ""),
                                    "qualified_name": str(row.get("qualified_name") or ""),
                                    "repo_id": str(row.get("repo_id") or ""),
                                    "project_id": str(row.get("project_id") or ""),
                                    "text_preview": str(row.get("text") or "")[:200],
                                },
                            )
                        )
                        seen_node_ids.add(graph_node_id)

                    # DENSITY BOOST: query ALL relationships among the collected
                    # endpoints, not just the original sample. This turns sparse
                    # star patterns into rich clusters when endpoints happen to
                    # share multiple connections.
                    if len(endpoint_ids) > 1:
                        density_rows = ladybug.query_csv(
                            f"""MATCH (a:GraphNode)-[r:GraphRel]->(b:GraphNode)
WHERE a.node_id IN [{id_list}] AND b.node_id IN [{id_list}]
RETURN a.node_id AS source_id, b.node_id AS target_id, r.rel_type AS type;"""
                        )
                        for rel in density_rows:
                            source_id = str(rel.get("source_id") or "").strip()
                            target_id = str(rel.get("target_id") or "").strip()
                            rel_type = str(rel.get("type") or "").strip()
                            if not source_id or not target_id:
                                continue
                            source_graph_id = f"ladybug:{source_id}"
                            target_graph_id = f"ladybug:{target_id}"
                            if source_graph_id in seen_node_ids and target_graph_id in seen_node_ids:
                                edge_id = f"ladybug-rel:{source_id}:{target_id}"
                                if not any(e["edge_id"] == edge_id for e in edges):
                                    edges.append(
                                        self._graph_edge(
                                            edge_id=edge_id,
                                            from_node_id=source_graph_id,
                                            to_node_id=target_graph_id,
                                            relation_type=rel_type or "RELATES_TO",
                                        )
                                    )

                title_parts: list[str] = ["Explore"]
                if repo_id:
                    title_parts.append(repo_id.replace("\\", "/").split("/")[-1] or repo_id)
                if project_id:
                    title_parts.append(project_id)

                return {
                    "status": "ok",
                    "seed": {
                        "seed_type": "explore",
                        "seed_id": "explore",
                        "title": " / ".join(title_parts),
                    },
                    "nodes": nodes,
                    "edges": edges,
                }
            except Exception as exc:
                logging.getLogger(__name__).warning(
                    "Ladybug explore_graph query failed: %s", exc, exc_info=True
                )

        # Fallback: return local notes/boards as a minimal graph
        for note in self.list_notes(workspace_id=workspace_id)[:limit]:
            note_id = str(note.get("note_id") or "")
            if not note_id:
                continue
            node_id = f"note:{note_id}"
            if node_id in seen_node_ids:
                continue
            nodes.append(
                self._graph_node(
                    node_id=node_id,
                    node_type="note",
                    title=str(note.get("title") or note_id),
                    subtitle="document",
                    metadata={"note_id": note_id},
                )
            )
            seen_node_ids.add(node_id)

        for board in self.list_boards(workspace_id=workspace_id)[:limit]:
            board_id = str(board.get("board_id") or "")
            if not board_id:
                continue
            node_id = f"board:{board_id}"
            if node_id in seen_node_ids:
                continue
            nodes.append(
                self._graph_node(
                    node_id=node_id,
                    node_type="board",
                    title=str(board.get("title") or board_id),
                    subtitle=str(board.get("board_type") or "board"),
                    metadata={"board_id": board_id},
                )
            )
            seen_node_ids.add(node_id)

        return {
            "status": "ok",
            "seed": {
                "seed_type": "explore",
                "seed_id": "explore",
                "title": "Explore",
            },
            "nodes": nodes,
            "edges": edges,
        }

    def ingest_board(
        self,
        *,
        workspace_id: str,
        board_id: str,
        payload: dict[str, Any],
    ) -> dict[str, Any] | None:
        """Create a manual ingest receipt for a full board.

        This method intentionally does not auto-write to Neo4j yet. Instead it
        records a durable ingest receipt and marks the board as graph-published
        so the later projection pipeline can work from a stable source document.
        """

        board = self.get_board(workspace_id=workspace_id, board_id=board_id)
        if board is None:
            return None
        ingest_id = str(uuid.uuid4())
        now = _utc_now()
        objects = board.get("objects", [])
        connectors = board.get("connectors", [])
        entity_count = len(payload.get("entity_hints") or [])
        relation_count = len(connectors) if payload.get("include_connectors") else 0
        board["graph_status"] = "board_ingested"
        board["ingested_at"] = now
        board["updated_at"] = now
        self._write_json(self._workspace_paths(workspace_id).boards_dir / f"{board_id}.json", board)
        ingest = {
            "ingest_id": ingest_id,
            "ingest_scope": "board",
            "board_id": board_id,
            "workspace_id": workspace_id,
            "project_id": payload.get("project_id"),
            "title": payload["title"],
            "summary": payload["summary"],
            "tags": payload.get("tags", []),
            "maturity": payload["maturity"],
            "object_ids": [item.get("object_id") for item in objects if item.get("object_id")],
            "connector_ids": [
                item.get("connector_id") for item in connectors if item.get("connector_id")
            ],
            "object_count": len(objects),
            "connector_count": len(connectors),
            "entity_count": entity_count,
            "relation_count": relation_count,
            "graph_status": "board_ingested",
            "ingested_at": now,
        }
        self._write_json(self._workspace_paths(workspace_id).ingests_dir / f"{ingest_id}.json", ingest)
        return ingest

    def ingest_selection(
        self,
        *,
        workspace_id: str,
        board_id: str,
        payload: dict[str, Any],
    ) -> tuple[dict[str, Any] | None, str | None]:
        """Create a manual ingest receipt for a selected board subset.

        Returns:
            Tuple of ``(receipt, error_code)``. ``error_code`` is ``None`` on
            success or one of:

            - ``board_not_found``
            - ``invalid_object_ids``
            - ``invalid_connector_ids``
        """

        board = self.get_board(workspace_id=workspace_id, board_id=board_id)
        if board is None:
            return None, "board_not_found"
        selected_object_ids = set(payload.get("object_ids") or [])
        selected_connector_ids = set(payload.get("connector_ids") or [])
        board_object_ids = {
            item.get("object_id") for item in board.get("objects", []) if item.get("object_id")
        }
        board_connector_ids = {
            item.get("connector_id")
            for item in board.get("connectors", [])
            if item.get("connector_id")
        }
        if not selected_object_ids.issubset(board_object_ids):
            return None, "invalid_object_ids"
        if not selected_connector_ids.issubset(board_connector_ids):
            return None, "invalid_connector_ids"

        ingest_id = str(uuid.uuid4())
        now = _utc_now()
        entity_count = len(payload.get("entity_hints") or [])
        receipt = {
            "ingest_id": ingest_id,
            "ingest_scope": "selection",
            "board_id": board_id,
            "workspace_id": workspace_id,
            "project_id": payload.get("project_id"),
            "title": payload["title"],
            "summary": payload["summary"],
            "tags": payload.get("tags", []),
            "maturity": payload["maturity"],
            "object_ids": sorted(selected_object_ids),
            "connector_ids": sorted(selected_connector_ids),
            "object_count": len(selected_object_ids),
            "connector_count": len(selected_connector_ids),
            "entity_count": entity_count,
            "relation_count": len(selected_connector_ids),
            "graph_status": "selection_ingested",
            "ingested_at": now,
        }
        board["graph_status"] = "selection_ingested"
        board["ingested_at"] = now
        board["updated_at"] = now
        self._write_json(self._workspace_paths(workspace_id).boards_dir / f"{board_id}.json", board)
        self._write_json(self._workspace_paths(workspace_id).ingests_dir / f"{ingest_id}.json", receipt)
        return receipt, None
