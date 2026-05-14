"""Workspace storage and graph-ingest foundation for the canvas feature.

This package is the first implementation step for the planned Obsidian-style
workspace layer:

- notes live as first-class documents
- boards live as first-class saved canvas assets
- connectors are stable board objects, not temporary UI gestures
- graph ingest is intentional and manual-first

The package starts with a pragmatic local filesystem store so the backend API
contract can stabilize before we widen into richer storage backends or deeper
Neo4j projection logic.
"""

from .store import WorkspaceStore

__all__ = ["WorkspaceStore"]
