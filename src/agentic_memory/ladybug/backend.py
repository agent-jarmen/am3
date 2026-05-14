"""LadybugDB adapter for Ladybug-native and GraphNode migration schemas.

This module is intentionally conservative. It talks to Ladybug through the
``lbug`` CLI instead of introducing a new Python binding while the backend is
still under evaluation. The first local database was a snapshot-derived
compatibility graph:

* ``GraphNode`` contains one row per original Neo4j node, including promoted
  fields used by Agentic Memory retrieval and the full raw ``properties_json``.
* ``GraphRel`` contains one row per original Neo4j relationship, with the
  original relationship type stored as ``rel_type``.

The current parity path can also read the native Ladybug schema where stable
Agentic Memory domains are first-class tables such as ``Chunk``, ``Function``,
``ResearchChunk``, ``ConversationTurn``, and ``MemoryEntity``. Native tables are
preferred when present because their ``embedding FLOAT[3072]`` columns can be
indexed by Ladybug's vector extension instead of being parsed from JSON text.

Most operations here are read-only. A narrow compatibility write path exists
for explicit agent memory entities and relations, but it is disabled unless
``AM_LADYBUG_ALLOW_WRITES=1`` is set. The adapter exists to let the MCP and HTTP
layers test whether Ladybug can support current Agentic Memory retrieval
patterns before we consider replacing or supplementing Neo4j in production.
"""

from __future__ import annotations

import csv
import json
import math
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from io import StringIO
from pathlib import Path
from typing import Any, Iterable
from uuid import uuid4

from agentic_memory.core.runtime_embedding import build_embedding_service
from agentic_memory.ladybug.schema import PROJECT_SCHEMA, TRACE_SCHEMA, native_schema_ddl
from agentic_memory.server.result_types import UnifiedMemoryHit, UnifiedSearchResponse
from agentic_memory.server.temporal_contract import TemporalRetrievalRequiredError


DEFAULT_LADYBUG_DB = Path(
    r"D:\code\agentic-memory\.migration\ladybugdb\agentic-memory-graphnode-20260430-104357.lbug"
)
DEFAULT_LADYBUG_CLI = Path(r"D:\code\agentic-memory\.migration\ladybugdb\tools\lbug.exe")
ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
PROGRESS_PREFIXES = ("Pipelines Finished:", "Current Pipeline Progress:")
csv.field_size_limit(sys.maxsize)


@dataclass(frozen=True)
class LadybugPaths:
    """Filesystem paths required to query a local Ladybug snapshot."""

    database: Path
    cli: Path


@dataclass(frozen=True)
class GraphNodeHit:
    """A compact retrieval row from ``GraphNode``."""

    node_id: str
    primary_label: str
    labels: str
    name: str
    path: str
    qualified_name: str
    repo_id: str
    project_id: str
    text: str
    properties_json: str = ""

    @property
    def properties(self) -> dict[str, Any]:
        """Return original Neo4j properties stored on the compatibility row."""

        return _loads_json_object(self.properties_json)


@dataclass(frozen=True)
class GraphNeighbor:
    """One relationship expansion row around a ``GraphNode``."""

    direction: str
    rel_type: str
    node_id: str
    primary_label: str
    name: str
    path: str
    text: str
    properties_json: str = ""

    @property
    def properties(self) -> dict[str, Any]:
        """Return original Neo4j properties for the neighboring node."""

        return _loads_json_object(self.properties_json)


@dataclass(frozen=True)
class GitHistoryRow:
    """Commit/file history row reconstructed from GraphNode/GraphRel data."""

    sha: str
    committed_at: str
    message_subject: str
    message_body: str
    author_name: str
    author_email: str
    change_type: str
    additions: int
    deletions: int


class LadybugGraphStore:
    """Access to a local Agentic Memory Ladybug graph snapshot.

    The class intentionally mimics a small subset of
    :class:`agentic_memory.ingestion.graph.KnowledgeGraphBuilder` so existing
    MCP and hosted HTTP code can be switched to Ladybug through one backend
    selection point. That compatibility surface is part of the parity spike;
    it should stay boring and explicit until we decide whether Ladybug deserves
    a native long-term schema.
    """

    def __init__(
        self,
        *,
        database: str | Path | None = None,
        cli: str | Path | None = None,
        timeout_seconds: int | None = None,
        allow_writes: bool | None = None,
    ) -> None:
        """Initialize the Ladybug adapter.

        Args:
            database: Optional path to the ``.lbug`` file. Defaults to
                ``AM_LADYBUG_DB_PATH`` or the local Phase 6 artifact.
            cli: Optional path to ``lbug.exe``. Defaults to
                ``AM_LADYBUG_CLI_PATH`` or the local downloaded CLI.
            timeout_seconds: Per-query CLI timeout. Defaults to
                ``AM_LADYBUG_TIMEOUT_SECONDS`` or 30 seconds.
            allow_writes: Whether mutation helpers may execute. Defaults to
                ``AM_LADYBUG_ALLOW_WRITES`` so production experiments can opt in
                without making the local snapshot easy to modify by accident.

        Raises:
            FileNotFoundError: If the resolved database or CLI path is missing.
        """

        self.paths = self._resolve_paths(database=database, cli=cli)
        self.timeout_seconds = (
            _env_int("AM_LADYBUG_TIMEOUT_SECONDS", 30)
            if timeout_seconds is None
            else timeout_seconds
        )
        self.allow_writes = (
            _truthy(os.getenv("AM_LADYBUG_ALLOW_WRITES"))
            if allow_writes is None
            else allow_writes
        )
        self.repo_id = os.getenv("AM_LADYBUG_REPO_ID", "").strip() or None
        self._native_memory_schema_available: bool | None = None
        self._table_names_cache: set[str] | None = None

    def stats(self) -> dict[str, str]:
        """Return basic graph counts from the Ladybug snapshot."""

        if self._has_tables("GraphNode", "GraphRel"):
            nodes = self._single_value('MATCH (n:GraphNode) RETURN count(n) AS nodes;', "nodes")
            relationships = self._single_value(
                'MATCH ()-[r:GraphRel]->() RETURN count(r) AS relationships;',
                "relationships",
            )
            schema_mode = "graphnode_compatibility"
        else:
            nodes = self._native_total_count(
                [
                    "File",
                    "Function",
                    "Class",
                    "Chunk",
                    "GitRepo",
                    "GitCommit",
                    "GitAuthor",
                    "GitFileVersion",
                    "ResearchReport",
                    "ResearchChunk",
                    "ResearchFinding",
                    "ConversationSession",
                    "ConversationTurn",
                    "MemoryEntity",
                    "Entity",
                ]
            )
            relationships = self._native_total_count(
                [
                    "DEFINES",
                    "IMPORTS",
                    "HAS_METHOD",
                    "DESCRIBES",
                    "CALLS",
                    "HAS_COMMIT",
                    "AUTHORED_BY",
                    "TOUCHES",
                    "VERSION_OF",
                    "HAS_CHUNK",
                    "RESEARCH_PART_OF",
                    "HAS_TURN",
                    "CONVERSATION_PART_OF",
                    "ABOUT",
                    "MENTIONS",
                    "CITES",
                    "MemoryEntityRelation",
                    "EntityRelation",
                ],
                relationship=True,
            )
            schema_mode = "native"
        return {
            "database": str(self.paths.database),
            "cli": str(self.paths.cli),
            "nodes": nodes,
            "relationships": relationships,
            "schema_mode": schema_mode,
        }

    def native_schema_statements(self) -> list[str]:
        """Return DDL for the native Ladybug schema Agentic Memory expects.

        The current migrated snapshot may still use the compatibility
        ``GraphNode`` / ``GraphRel`` tables. Exposing the native DDL here gives
        migration scripts and operators one canonical contract to apply when
        creating a new Ladybug database that models Agentic Memory domains as
        first-class Ladybug tables.
        """

        return native_schema_ddl()

    def native_schema_status(self) -> dict[str, Any]:
        """Report which native Ladybug table groups this adapter can use now."""

        return {
            "native_project": self._has_tables("Project"),
            "explicit_memory": self._has_native_memory_schema(),
            "native_code": self._has_tables("Chunk", "Function", "Class", "DESCRIBES"),
            "mode": (
                "native_with_compat_fallback"
                if self._has_tables("Chunk", "Function", "Class")
                else "native_explicit_memory_with_compat_fallback"
                if self._has_native_memory_schema()
                else "graphnode_compatibility"
            ),
        }

    def top_primary_labels(self, *, limit: int = 10) -> list[dict[str, str]]:
        """Return the most common node domains for the active schema.

        Compatibility snapshots store every imported Neo4j node in
        ``GraphNode.primary_label``. Native Ladybug databases instead split
        nodes into first-class domain tables, so this method reports table
        names as the label-equivalent summary used by MCP status output.
        """

        if not self._has_tables("GraphNode"):
            return self._top_native_tables(
                [
                    "File",
                    "Function",
                    "Class",
                    "Chunk",
                    "GitRepo",
                    "GitCommit",
                    "GitAuthor",
                    "GitFileVersion",
                    "ResearchReport",
                    "ResearchChunk",
                    "ResearchFinding",
                    "ConversationSession",
                    "ConversationTurn",
                    "MemoryEntity",
                    "Entity",
                ],
                name_key="primary_label",
                limit=limit,
            )

        rows = self.query_csv(
            f"""
MATCH (n:GraphNode)
RETURN n.primary_label AS primary_label, count(n) AS count
ORDER BY count DESC
LIMIT {self._safe_limit(limit)};
"""
        )
        return rows

    def top_relationship_types(self, *, limit: int = 10) -> list[dict[str, str]]:
        """Return the most common relationship domains for the active schema.

        Native Ladybug databases model relationships as typed relationship
        tables. Reporting those table names keeps the standalone MCP stats tool
        useful after the GraphNode/GraphRel compatibility tables are gone.
        """

        if not self._has_tables("GraphRel"):
            return self._top_native_tables(
                [
                    "DEFINES",
                    "IMPORTS",
                    "HAS_METHOD",
                    "DESCRIBES",
                    "CALLS",
                    "HAS_COMMIT",
                    "AUTHORED_BY",
                    "TOUCHES",
                    "VERSION_OF",
                    "HAS_CHUNK",
                    "RESEARCH_PART_OF",
                    "HAS_TURN",
                    "CONVERSATION_PART_OF",
                    "ABOUT",
                    "MENTIONS",
                    "CITES",
                    "EntityRelation",
                    "MemoryEntityRelation",
                ],
                name_key="rel_type",
                limit=limit,
                relationship=True,
            )

        rows = self.query_csv(
            f"""
MATCH ()-[r:GraphRel]->()
RETURN r.rel_type AS rel_type, count(r) AS count
ORDER BY count DESC
LIMIT {self._safe_limit(limit)};
"""
        )
        return rows

    def search(
        self,
        query: str,
        *,
        limit: int = 5,
        primary_label: str | None = None,
        primary_labels: list[str] | None = None,
        repo_id: str | None = None,
        project_id: str | None = None,
    ) -> list[GraphNodeHit]:
        """Search promoted text/name/path fields in ``GraphNode``.

        Args:
            query: Case-sensitive substring to search for.
            limit: Maximum returned rows.
            primary_label: Optional exact label filter such as ``Function`` or
                ``Turn``.
            primary_labels: Optional list of accepted label filters.
            repo_id: Optional exact repository id filter.
            project_id: Optional exact project id filter.

        Returns:
            Parsed ``GraphNodeHit`` rows.
        """

        query = query.strip()
        if not query:
            return []
        if not self._has_tables("GraphNode"):
            return self._native_search(
                query,
                limit=limit,
                primary_label=primary_label,
                primary_labels=primary_labels,
                repo_id=repo_id,
                project_id=project_id,
            )
        where_parts = [self._contains_clause(query)]
        labels = [label for label in (primary_labels or []) if label]
        if primary_label:
            labels.append(primary_label)
        if labels:
            label_filter = " OR ".join(
                f'n.primary_label = "{self._escape(label)}"' for label in sorted(set(labels))
            )
            where_parts.append(f"({label_filter})")
        if repo_id:
            where_parts.append(f'n.repo_id = "{self._escape(repo_id)}"')
        if project_id:
            where_parts.append(f'n.project_id = "{self._escape(project_id)}"')

        rows = self.query_csv(
            f"""
MATCH (n:GraphNode)
WHERE {" AND ".join(where_parts)}
RETURN n.node_id AS node_id,
       n.primary_label AS primary_label,
       n.labels AS labels,
       n.name AS name,
       n.path AS path,
       n.qualified_name AS qualified_name,
       n.repo_id AS repo_id,
       n.project_id AS project_id,
       n.text AS text,
       n.properties_json AS properties_json
LIMIT {self._safe_limit(limit)};
"""
        )
        return [self._hit_from_row(row) for row in rows]

    def semantic_search(
        self,
        query: str,
        limit: int = 5,
        *,
        repo_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Return Neo4j-like code search rows from Ladybug graph data.

        Existing MCP and HTTP code search call ``KnowledgeGraphBuilder`` through
        this method. For the Ladybug spike, the method currently performs
        lexical search over ``Function``, ``Class``, ``File``, and ``Chunk``
        compatibility rows, then returns the same field names the formatting and
        unified-search code already understand.

        Args:
            query: Natural-language or keyword query.
            limit: Maximum returned rows.
            repo_id: Optional exact stored ``repo_id`` filter. When omitted,
                ``AM_LADYBUG_REPO_ID`` can supply a process default.

        Returns:
            List of dictionaries with ``name``, ``sig``, ``score``, ``text``,
            ``path``, ``repo_id``, ``labels``, and retrieval provenance.

        Note:
            Ladybug does not yet expose a native vector index. The parity path
            therefore reads migrated chunk embeddings from ``properties_json``
            and performs a bounded local cosine scan, then merges those dense
            candidates with lexical matches using the same reciprocal-rank
            fusion shape as ``KnowledgeGraphBuilder.semantic_search``.
        """

        resolved_repo_id = repo_id or self.repo_id
        safe_limit = self._safe_limit(limit)
        dense_limit = _env_int("AM_CODE_DENSE_TOP_K", max(safe_limit * 8, safe_limit))
        lexical_limit = _env_int("AM_CODE_LEXICAL_TOP_K", max(safe_limit * 4, safe_limit))
        query_vector = self._query_embedding(query)
        dense_rows: list[dict[str, Any]] = []
        if _is_valid_vector(query_vector):
            dense_rows = self._vector_candidate_search(
                query_vector,
                limit=dense_limit,
                repo_id=resolved_repo_id,
            )
        if self._has_tables("Chunk", "Function", "Class"):
            rows = self._native_code_lexical_search(query, limit=lexical_limit, repo_id=resolved_repo_id)
        else:
            hits = self.search(
                query,
                limit=lexical_limit,
                primary_labels=["Function", "Class", "File", "Chunk"],
                repo_id=resolved_repo_id,
            )
            rows = [self._compat_code_hit_to_candidate(hit, rank=rank) for rank, hit in enumerate(hits, start=1)]
        return self._merge_code_candidate_rows(
            dense_rows=dense_rows,
            lexical_rows=rows,
            limit=safe_limit,
            vector_attempted=_is_valid_vector(query_vector),
        )

    def has_git_graph_data(self) -> bool:
        """Return whether the snapshot contains migrated git commit rows."""

        if self._has_tables("GitCommit"):
            return _int_value(self._single_value("MATCH (n:GitCommit) RETURN count(n) AS count;", "count")) > 0
        if not self._has_tables("GraphNode"):
            return False
        count = self._single_value(
            'MATCH (n:GraphNode) WHERE n.primary_label = "GitCommit" RETURN count(n) AS count;',
            "count",
        )
        return _int_value(count) > 0

    def search_all_memory(
        self,
        query: str,
        *,
        limit: int = 10,
        project_id: str | None = None,
        repo_id: str | None = None,
        modules: list[str] | None = None,
    ) -> list[GraphNodeHit]:
        """Search across code, conversation, research, and explicit memory rows.

        This is the Ladybug equivalent of the production MCP's broad
        ``search_all_memory`` route. It is lexical today; the result shape and
        module filters are intentionally close to production so we can evaluate
        whether Ladybug's graph model is good enough before adding embeddings.
        """

        module_labels = {
            "code": ["Function", "Class", "File", "Chunk"],
            "conversation": ["Turn"],
            "web": ["Report", "Finding", "Chunk"],
            "research": ["Report", "Finding", "Chunk"],
            "memory": ["MemoryEntity"],
            "git": ["GitCommit", "GitFileVersion", "GitIssue", "GitPullRequest"],
        }
        selected = [part.strip().lower() for part in modules or [] if part.strip()]
        labels: list[str] = []
        if selected:
            for module in selected:
                labels.extend(module_labels.get(module, []))
        if not self._has_tables("GraphNode"):
            return self._native_search_all_memory(
                query,
                limit=limit,
                project_id=project_id,
                repo_id=repo_id,
                modules=selected,
            )
        return self.search(
            query,
            limit=limit,
            primary_labels=sorted(set(labels)) if labels else None,
            repo_id=repo_id,
            project_id=project_id,
        )

    def _native_search_all_memory(
        self,
        query: str,
        *,
        limit: int,
        project_id: str | None,
        repo_id: str | None,
        modules: list[str],
    ) -> list[GraphNodeHit]:
        """Search native Ladybug domain tables for broad memory results.

        Hosted routes call ``search_all_memory`` directly; once the migration
        moved from ``GraphNode`` to native tables, those routes needed a native
        lexical path instead of treating the native DB as empty.
        """

        selected = set(modules or ["code", "research", "conversation", "memory", "git", "project"])
        rows: list[GraphNodeHit] = []
        value = self._escape(query.strip())
        predicate = self._native_text_search_predicate(
            alias="n",
            fields=("title", "text"),
            query=query,
        )
        if not predicate:
            return []
        safe_limit = self._safe_limit(limit, max_limit=1000)

        def add_hits(table: str, cypher: str) -> None:
            if len(rows) >= safe_limit or not self._has_tables(table):
                return
            for row in self.query_csv(cypher):
                rows.append(self._native_row_to_hit(row))
                if len(rows) >= safe_limit:
                    break

        if "code" in selected:
            repo_filter = f'AND n.repo_id = "{self._escape(repo_id)}"' if repo_id else ""
            add_hits(
                "Function",
                f"""
MATCH (n:Function)
WHERE (n.name CONTAINS "{value}" OR n.qualified_name CONTAINS "{value}" OR n.signature CONTAINS "{value}" OR n.text CONTAINS "{value}" OR n.path CONTAINS "{value}")
{repo_filter}
RETURN n.id AS node_id, "Function" AS primary_label, "Function" AS labels, n.name AS name, n.path AS path, n.qualified_name AS qualified_name, n.repo_id AS repo_id, "" AS project_id, n.text AS text, n.properties_json AS properties_json
LIMIT {safe_limit};
""",
            )
            add_hits(
                "Class",
                f"""
MATCH (n:Class)
WHERE (n.name CONTAINS "{value}" OR n.qualified_name CONTAINS "{value}" OR n.text CONTAINS "{value}" OR n.path CONTAINS "{value}")
{repo_filter}
RETURN n.id AS node_id, "Class" AS primary_label, "Class" AS labels, n.name AS name, n.path AS path, n.qualified_name AS qualified_name, n.repo_id AS repo_id, "" AS project_id, n.text AS text, n.properties_json AS properties_json
LIMIT {safe_limit};
""",
            )
            add_hits(
                "File",
                f"""
MATCH (n:File)
WHERE (n.name CONTAINS "{value}" OR n.text CONTAINS "{value}" OR n.path CONTAINS "{value}")
{repo_filter}
RETURN n.id AS node_id, "File" AS primary_label, "File" AS labels, n.name AS name, n.path AS path, n.path AS qualified_name, n.repo_id AS repo_id, "" AS project_id, n.text AS text, n.properties_json AS properties_json
LIMIT {safe_limit};
""",
            )
            add_hits(
                "Chunk",
                f"""
MATCH (n:Chunk)
WHERE (n.name CONTAINS "{value}" OR n.text CONTAINS "{value}" OR n.path CONTAINS "{value}")
{repo_filter}
RETURN n.id AS node_id, "Chunk" AS primary_label, "Chunk" AS labels, n.name AS name, n.path AS path, n.path AS qualified_name, n.repo_id AS repo_id, "" AS project_id, n.text AS text, n.properties_json AS properties_json
LIMIT {safe_limit};
""",
            )

        if {"web", "research"} & selected:
            project_filter = f'AND n.project_id = "{self._escape(project_id)}"' if project_id else ""
            for table in ("ResearchReport", "ResearchChunk", "ResearchFinding"):
                add_hits(
                    table,
                    f"""
MATCH (n:{table})
WHERE (n.title CONTAINS "{value}" OR n.text CONTAINS "{value}" OR n.project_id CONTAINS "{value}")
{project_filter}
RETURN n.id AS node_id, "{table}" AS primary_label, "{table}" AS labels, n.title AS name, "" AS path, n.title AS qualified_name, "" AS repo_id, n.project_id AS project_id, n.text AS text, n.properties_json AS properties_json
LIMIT {safe_limit};
""",
                )

        if "conversation" in selected:
            project_filter = f'AND n.project_id = "{self._escape(project_id)}"' if project_id else ""
            add_hits(
                "ConversationTurn",
                f"""
MATCH (n:ConversationTurn)
WHERE (n.text CONTAINS "{value}" OR n.role CONTAINS "{value}" OR n.session_id CONTAINS "{value}")
{project_filter}
RETURN n.id AS node_id, "ConversationTurn" AS primary_label, "ConversationTurn" AS labels, n.role AS name, "" AS path, n.session_id AS qualified_name, "" AS repo_id, n.project_id AS project_id, n.text AS text, n.properties_json AS properties_json
LIMIT {safe_limit};
""",
            )

        if "memory" in selected:
            repo_filter = f'AND n.repo_id = "{self._escape(repo_id)}"' if repo_id else ""
            add_hits(
                "MemoryEntity",
                f"""
MATCH (n:MemoryEntity)
WHERE (n.name CONTAINS "{value}" OR n.entity_type CONTAINS "{value}" OR n.observation_text CONTAINS "{value}")
{repo_filter}
RETURN n.id AS node_id, "MemoryEntity" AS primary_label, "MemoryEntity" AS labels, n.name AS name, "" AS path, n.name AS qualified_name, n.repo_id AS repo_id, n.project_id AS project_id, n.observation_text AS text, n.metadata_json AS properties_json
LIMIT {safe_limit};
""",
            )

        if "git" in selected:
            repo_filter = f'AND n.repo_id = "{self._escape(repo_id)}"' if repo_id else ""
            add_hits(
                "GitCommit",
                f"""
MATCH (n:GitCommit)
WHERE (n.sha CONTAINS "{value}" OR n.message_subject CONTAINS "{value}" OR n.message_body CONTAINS "{value}")
{repo_filter}
RETURN n.id AS node_id, "GitCommit" AS primary_label, "GitCommit" AS labels, n.sha AS name, "" AS path, n.sha AS qualified_name, n.repo_id AS repo_id, "" AS project_id, n.message_subject AS text, n.properties_json AS properties_json
LIMIT {safe_limit};
""",
            )
        if "project" in selected:
            add_hits(
                "Project",
                f"""
MATCH (n:Project)
WHERE (n.repo_id CONTAINS "{value}" OR n.display_name CONTAINS "{value}")
RETURN n.id AS node_id, "Project" AS primary_label, "Project" AS labels, n.display_name AS name, "" AS path, n.repo_id AS qualified_name, n.repo_id AS repo_id, "" AS project_id, n.display_name AS text, n.properties_json AS properties_json
LIMIT {safe_limit};
""",
            )
        return rows[:safe_limit]

    def unified_search(
        self,
        *,
        query: str,
        limit: int = 10,
        project_id: str | None = None,
        repo_id: str | None = None,
        as_of: str | None = None,
        modules: Iterable[str] | None = None,
        fail_on_temporal_errors: bool = False,
    ) -> UnifiedSearchResponse:
        """Return unified-search results from Ladybug compatibility rows.

        This is the hosted HTTP/MCP adapter for the spike. It mirrors the
        structured result type returned by the Neo4j-backed unified search path,
        but retrieval is currently lexical over migrated ``GraphNode`` rows.

        Args:
            query: User query string.
            limit: Maximum number of normalized hits.
            project_id: Optional in-account project filter.
            repo_id: Optional code repository filter.
            as_of: Accepted for API parity. Ladybug lexical search does not
                enforce historical cutoffs yet.
            modules: Optional subset of ``code``, ``web``, ``research``,
                ``conversation``, ``git``, or ``memory``.
            fail_on_temporal_errors: Preserve public hosted truthfulness. When
                enabled and a temporal-owned module is requested, Ladybug refuses
                to return lexical-only research/conversation results unless
                ``AM_LADYBUG_TEMPORAL_READY=1`` has been set by a validated
                temporal integration.

        Returns:
            ``UnifiedSearchResponse`` containing normalized Ladybug hits.

        Raises:
            TemporalRetrievalRequiredError: If public temporal fail-closed
                semantics are required but Ladybug temporal readiness has not
                been proven.
        """

        requested_modules = [part.strip().lower() for part in modules or [] if part.strip()]
        selected_modules = requested_modules or ["code", "web", "conversation"]
        temporal_modules = {"web", "research", "conversation"}
        if (
            fail_on_temporal_errors
            and temporal_modules.intersection(selected_modules)
        ):
            raise TemporalRetrievalRequiredError(
                module="ladybug",
                reason="ladybug_temporal_not_ready",
                message=(
                    "Temporal-first retrieval is required for this surface, "
                    "but Ladybug temporal parity has not been validated."
                ),
            )

        if set(selected_modules) == {"code"}:
            code_rows = self.semantic_search(query, limit=limit, repo_id=repo_id)
            normalized_code: list[UnifiedMemoryHit] = []
            for rank, row in enumerate(code_rows, start=1):
                provenance = dict(row.get("retrieval_provenance") or {})
                provenance["temporal_required"] = fail_on_temporal_errors
                provenance["temporal_ready"] = False
                provenance["as_of_accepted_but_not_applied"] = bool(as_of)
                normalized_code.append(
                    UnifiedMemoryHit(
                        module="code",
                        source_kind="code_entity",
                        source_id=str(row.get("sig") or row.get("path") or row.get("name") or ""),
                        title=str(row.get("name") or row.get("sig") or row.get("path") or "Code result"),
                        excerpt=clip(str(row.get("text") or ""), 300),
                        score=float(row.get("score") or 0.0),
                        baseline_score=float(row.get("score") or 0.0),
                        temporal_applied=False,
                        retrieval_provenance=provenance,
                        metadata={
                            "path": str(row.get("path") or ""),
                            "repo_id": str(row.get("repo_id") or ""),
                            "labels": row.get("labels") or [],
                        },
                    )
                )
            return UnifiedSearchResponse(results=normalized_code)

        hits = self.search_all_memory(
            query,
            limit=limit,
            project_id=project_id,
            repo_id=repo_id,
            modules=selected_modules,
        )
        normalized: list[UnifiedMemoryHit] = []
        for rank, hit in enumerate(hits, start=1):
            props = hit.properties
            module = _module_for_primary_label(hit.primary_label)
            source_id = hit.qualified_name or hit.path or hit.node_id
            if hit.primary_label == "Turn":
                session_id = str(props.get("session_id") or "").strip()
                turn_index = props.get("turn_index")
                if session_id and turn_index is not None:
                    source_id = f"{session_id}:{turn_index}"
            metadata = {
                "node_id": hit.node_id,
                "primary_label": hit.primary_label,
                "labels": hit.labels,
                "path": hit.path,
                "repo_id": hit.repo_id,
                "project_id": hit.project_id,
            }
            for key in (
                "session_id",
                "turn_index",
                "role",
                "content",
                "source_agent",
                "timestamp",
                "ingested_at",
                "workspace_id",
                "device_id",
                "agent_id",
                "entities",
                "entity_types",
            ):
                if key in props:
                    metadata[key] = props[key]
            normalized.append(
                UnifiedMemoryHit(
                    module=module,
                    source_kind=_source_kind_for_primary_label(hit.primary_label),
                    source_id=source_id,
                    title=hit.name or hit.qualified_name or hit.path,
                    excerpt=clip(hit.text, 300),
                    score=1.0 / float(rank),
                    baseline_score=1.0 / float(rank),
                    temporal_applied=False,
                    retrieval_provenance={
                        "backend": "ladybug",
                        "retrieval_mode": "ladybug_lexical_unified",
                        "candidate_sources": ["lexical"],
                        "rank": rank,
                        "vector_search_applied": False,
                        "temporal_required": fail_on_temporal_errors,
                        "temporal_ready": False,
                        "as_of_accepted_but_not_applied": bool(as_of),
                    },
                    metadata=metadata,
                )
            )
        return UnifiedSearchResponse(results=normalized)

    def get_node(self, node_id: str) -> GraphNodeHit | None:
        """Return one node by source Neo4j ``elementId``."""

        rows = self.query_csv(
            f"""
MATCH (n:GraphNode)
WHERE n.node_id = "{self._escape(node_id)}"
RETURN n.node_id AS node_id,
       n.primary_label AS primary_label,
       n.labels AS labels,
       n.name AS name,
       n.path AS path,
       n.qualified_name AS qualified_name,
       n.repo_id AS repo_id,
       n.project_id AS project_id,
       n.text AS text,
       n.properties_json AS properties_json
LIMIT 1;
"""
        )
        if not rows:
            return None
        return self._hit_from_row(rows[0])

    def expand(
        self,
        node_id: str,
        *,
        direction: str = "both",
        rel_type: str | None = None,
        limit: int = 20,
    ) -> list[GraphNeighbor]:
        """Expand one hop around a node.

        Args:
            node_id: Source Neo4j ``elementId`` stored in ``GraphNode.node_id``.
            direction: ``out``, ``in``, or ``both``.
            rel_type: Optional original Neo4j relationship type filter.
            limit: Maximum rows across all requested directions.

        Returns:
            Neighbor rows with direction and relationship metadata.
        """

        direction = direction.lower().strip()
        if direction not in {"out", "in", "both"}:
            raise ValueError("direction must be one of: out, in, both")
        safe_limit = self._safe_limit(limit, max_limit=100)
        rel_filter = (
            f' AND r.rel_type = "{self._escape(rel_type)}"'
            if rel_type and rel_type.strip()
            else ""
        )

        parts: list[str] = []
        if direction in {"out", "both"}:
            parts.append(
                f"""
MATCH (n:GraphNode)-[r:GraphRel]->(m:GraphNode)
WHERE n.node_id = "{self._escape(node_id)}"{rel_filter}
RETURN "out" AS direction,
       r.rel_type AS rel_type,
       m.node_id AS node_id,
       m.primary_label AS primary_label,
       m.name AS name,
       m.path AS path,
       m.text AS text,
       m.properties_json AS properties_json
LIMIT {safe_limit};
"""
            )
        if direction in {"in", "both"}:
            parts.append(
                f"""
MATCH (m:GraphNode)-[r:GraphRel]->(n:GraphNode)
WHERE n.node_id = "{self._escape(node_id)}"{rel_filter}
RETURN "in" AS direction,
       r.rel_type AS rel_type,
       m.node_id AS node_id,
       m.primary_label AS primary_label,
       m.name AS name,
       m.path AS path,
       m.text AS text,
       m.properties_json AS properties_json
LIMIT {safe_limit};
"""
            )

        neighbors: list[GraphNeighbor] = []
        for query in parts:
            for row in self.query_csv(query):
                neighbors.append(
                    GraphNeighbor(
                        direction=row.get("direction", ""),
                        rel_type=row.get("rel_type", ""),
                        node_id=row.get("node_id", ""),
                        primary_label=row.get("primary_label", ""),
                        name=row.get("name", ""),
                        path=row.get("path", ""),
                        text=row.get("text", ""),
                        properties_json=row.get("properties_json", ""),
                    )
                )
        return neighbors[:safe_limit]

    def project_list(self, *, limit: int = 100) -> list[dict[str, str]]:
        """Return repo/project identifiers represented in the Ladybug graph."""

        if self._table_names() & {
            "Function",
            "Class",
            "File",
            "Chunk",
            "GitRepo",
            "ResearchReport",
            "ConversationSession",
            "MemoryEntity",
        }:
            return self._native_project_list(limit=limit)

        return self.query_csv(
            f"""
MATCH (n:GraphNode)
RETURN n.repo_id AS repo_id,
       n.project_id AS project_id,
       count(n) AS node_count
ORDER BY node_count DESC
LIMIT {self._safe_limit(limit, max_limit=500)};
"""
        )

    def repo_identity_rows(self) -> list[dict[str, Any]]:
        """Return repo identity rows in the shape used by repo-id resolution.

        Neo4j-backed resolution queries ``GitRepo`` nodes directly through the
        driver. Ladybug does not expose that driver API, so this explicit method
        lets the shared repo-identity helper keep the same outward behavior
        without pretending Ladybug is a Neo4j driver.
        """

        if self._table_names() & {"GitRepo", "Function", "Class", "File", "Chunk"}:
            return self._native_repo_identity_rows()

        git_rows = self.query_csv(
            """
MATCH (n:GraphNode)
WHERE n.primary_label = "GitRepo"
RETURN n.repo_id AS repo_id,
       n.path AS root_path,
       n.properties_json AS properties_json
LIMIT 500;
"""
        )
        seen: dict[str, dict[str, Any]] = {}
        for row in git_rows:
            repo_id = str(row.get("repo_id") or "").strip()
            if not repo_id or repo_id in seen:
                continue
            props = _loads_json_object(row.get("properties_json", ""))
            seen[repo_id] = {
                "repo_id": repo_id,
                "root_path": props.get("root_path") or row.get("root_path") or repo_id,
                "remote_url": props.get("remote_url"),
            }

        fallback_rows = self.query_csv(
            """
MATCH (n:GraphNode)
WHERE n.repo_id <> ""
RETURN DISTINCT n.repo_id AS repo_id
LIMIT 500;
"""
        )
        for row in fallback_rows:
            repo_id = str(row.get("repo_id") or "").strip()
            if not repo_id or repo_id in seen:
                continue
            seen[repo_id] = {
                "repo_id": repo_id,
                "root_path": repo_id,
                "remote_url": None,
            }
        return list(seen.values())

    def project_ids(self) -> list[str]:
        """Return distinct non-empty ``project_id`` values from GraphNode rows."""

        if self._table_names() & {
            "Project",
            "ResearchReport",
            "ResearchChunk",
            "ResearchFinding",
            "ConversationSession",
            "ConversationTurn",
            "MemoryEntity",
        }:
            return self._native_project_ids()

        rows = self.query_csv(
            """
MATCH (n:GraphNode)
WHERE n.project_id <> ""
RETURN DISTINCT n.project_id AS project_id
ORDER BY project_id
LIMIT 1000;
"""
        )
        return [str(row.get("project_id")) for row in rows if row.get("project_id")]

    def project_ids_for_account(self, account_id: str) -> list[str]:
        """Return distinct native project ids visible to one hosted account.

        Public MCP cannot use the broad ``project_ids()`` helper because that
        would leak cross-account project names once Ladybug stores multiple
        hosted accounts in one database. This account-scoped variant is the
        native Ladybug equivalent of the Neo4j ``WHERE n.account_id = $id``
        discovery query used by the public tenant helper.
        """

        normalized_account = str(account_id or "").strip()
        if not normalized_account:
            return []
        if self._table_names() & {
            "ResearchReport",
            "ResearchChunk",
            "ResearchFinding",
            "ConversationSession",
            "ConversationTurn",
            "MemoryEntity",
        }:
            return self._native_project_ids(account_id=normalized_account)
        return []

    def _native_project_list(self, *, limit: int = 100) -> list[dict[str, str]]:
        """Return repo/project counts from first-class native Ladybug tables."""

        selects: list[str] = []
        if "Project" in self._table_names():
            selects.append(
                """
MATCH (n:Project)
WHERE n.repo_id <> ""
RETURN n.repo_id AS repo_id, "" AS project_id, count(n) AS node_count
"""
            )
        for table in ("Function", "Class", "File", "Chunk", "GitRepo"):
            if table not in self._table_names():
                continue
            selects.append(
                f"""
MATCH (n:{table})
WHERE n.repo_id <> ""
RETURN n.repo_id AS repo_id, "" AS project_id, count(n) AS node_count
"""
            )
        for table in (
            "ResearchReport",
            "ResearchChunk",
            "ResearchFinding",
            "ConversationSession",
            "ConversationTurn",
            "MemoryEntity",
        ):
            if table not in self._table_names():
                continue
            selects.append(
                f"""
MATCH (n:{table})
WHERE n.project_id <> ""
RETURN "" AS repo_id, n.project_id AS project_id, count(n) AS node_count
"""
            )
        if not selects:
            return []
        return self.query_csv(
            f"""
{"UNION ALL".join(selects)}
ORDER BY node_count DESC
LIMIT {self._safe_limit(limit, max_limit=500)};
"""
        )

    def _native_repo_identity_rows(self) -> list[dict[str, Any]]:
        """Return repo ids stored in native Ladybug code/git tables.

        Native snapshots do not have ``GraphNode`` compatibility rows, so repo
        resolution must inspect first-class tables directly. ``GitRepo`` rows
        carry the richest metadata when present; code tables are a fallback so
        scoped searches still work on partial native imports.
        """

        seen: dict[str, dict[str, Any]] = {}
        if self._has_tables("GitRepo"):
            for row in self.query_csv(
                """
MATCH (n:GitRepo)
WHERE n.repo_id <> ""
RETURN n.repo_id AS repo_id,
       n.root_path AS root_path,
       n.remote_url AS remote_url,
       n.properties_json AS properties_json
LIMIT 500;
"""
            ):
                repo_id = str(row.get("repo_id") or "").strip()
                if not repo_id or repo_id in seen:
                    continue
                props = _loads_json_object(row.get("properties_json", ""))
                seen[repo_id] = {
                    "repo_id": repo_id,
                    "root_path": props.get("root_path") or row.get("root_path") or repo_id,
                    "remote_url": props.get("remote_url") or row.get("remote_url"),
                }

        if self._has_tables("Project"):
            for row in self.query_csv(
                """
MATCH (n:Project)
WHERE n.repo_id <> ""
RETURN n.repo_id AS repo_id,
       n.repo_id AS root_path,
       "" AS remote_url,
       n.properties_json AS properties_json
LIMIT 500;
"""
            ):
                repo_id = str(row.get("repo_id") or "").strip()
                if not repo_id or repo_id in seen:
                    continue
                props = _loads_json_object(row.get("properties_json", ""))
                seen[repo_id] = {
                    "repo_id": repo_id,
                    "root_path": props.get("root_path") or row.get("root_path") or repo_id,
                    "remote_url": props.get("remote_url") or None,
                }

        selects: list[str] = []
        for table in ("Function", "Class", "File", "Chunk"):
            if table in self._table_names():
                selects.append(
                    f"""
MATCH (n:{table})
WHERE n.repo_id <> ""
RETURN DISTINCT n.repo_id AS repo_id
"""
                )
        if selects:
            for row in self.query_csv(f"{'UNION ALL'.join(selects)}LIMIT 1000;"):
                repo_id = str(row.get("repo_id") or "").strip()
                if not repo_id or repo_id in seen:
                    continue
                seen[repo_id] = {
                    "repo_id": repo_id,
                    "root_path": repo_id,
                    "remote_url": None,
                }
        return list(seen.values())

    def _native_project_ids(self, *, account_id: str | None = None) -> list[str]:
        """Return project ids from native research, chat, and memory tables."""

        selects: list[str] = []
        account_filter = f'AND n.account_id = "{self._escape(account_id)}"' if account_id else ""
        if "Project" in self._table_names():
            selects.append(
                """
MATCH (n:Project)
WHERE n.repo_id <> ""
RETURN DISTINCT n.repo_id AS project_id
"""
            )
        for table in (
            "ResearchReport",
            "ResearchChunk",
            "ResearchFinding",
            "ConversationSession",
            "ConversationTurn",
            "MemoryEntity",
        ):
            if table in self._table_names():
                selects.append(
                    f"""
MATCH (n:{table})
WHERE n.project_id <> ""
  {account_filter}
RETURN DISTINCT n.project_id AS project_id
"""
                )
        if not selects:
            return []
        rows = self.query_csv(
            f"""
{"UNION ALL".join(selects)}
ORDER BY project_id
LIMIT 1000;
"""
        )
        return sorted({str(row.get("project_id")) for row in rows if row.get("project_id")})

    def _ensure_native_project_schema(self) -> None:
        """Create the native ``Project`` marker table on writable databases.

        The large migrated snapshots were produced before the Project marker
        table existed. Scope tools need to register typo-checked repo ids even
        before any code or memory rows have been written, so this helper applies
        the small schema extension lazily during an explicit write operation.
        """

        if self._has_tables("Project"):
            return
        for statement in PROJECT_SCHEMA.ddl:
            self.execute(statement)
        self._table_names_cache = None

    def _create_native_project_marker(self, repo_id: str, *, display_name: str | None) -> dict[str, Any]:
        """Create or update one native project/repo marker row."""

        self._ensure_native_project_schema()
        now = datetime.now(timezone.utc).isoformat()
        rows = self.query_csv(
            f"""
MATCH (n:Project)
WHERE n.repo_id = "{self._escape(repo_id)}"
RETURN n.id AS id,
       n.properties_json AS properties_json
LIMIT 1;
"""
        )
        props = {
            "repo_id": repo_id,
            "display_name": display_name,
            "storage_mode": "native",
        }
        if rows:
            existing_props = _loads_json_object(rows[0].get("properties_json", ""))
            existing_props.update({key: value for key, value in props.items() if value is not None})
            existing_props["updated_at"] = now
            self.execute(
                f"""
MATCH (n:Project)
WHERE n.id = "{self._escape(rows[0].get("id", ""))}"
SET n.display_name = "{self._escape(display_name or repo_id)}",
    n.updated_at = "{self._escape(now)}",
    n.properties_json = "{self._escape(json.dumps(existing_props, sort_keys=True))}";
"""
            )
            return {
                "repo_id": repo_id,
                "display_name": existing_props.get("display_name"),
                "created": False,
                "storage_mode": "native",
            }

        marker_id = f"ladybug:project:{uuid4()}"
        props["created_at"] = now
        props["updated_at"] = now
        self.execute(
            f"""
CREATE (n:Project {{
  id: "{self._escape(marker_id)}",
  repo_id: "{self._escape(repo_id)}",
  display_name: "{self._escape(display_name or repo_id)}",
  created_at: "{self._escape(now)}",
  updated_at: "{self._escape(now)}",
  properties_json: "{self._escape(json.dumps(props, sort_keys=True))}"
}});
"""
        )
        return {
            "repo_id": repo_id,
            "display_name": display_name,
            "created": True,
            "storage_mode": "native",
        }

    def create_project_marker(self, repo_id: str, display_name: str | None = None) -> dict[str, Any]:
        """Create a lightweight project marker.

        The Neo4j backend stores ``(:Project {repo_id})`` marker nodes so scope
        commands can validate newly named projects before any memories exist.
        Native Ladybug stores the same logical marker in ``Project``. Older
        compatibility snapshots still use a ``GraphNode`` row with
        ``primary_label = "Project"``.
        """

        self._require_writes()
        clean_repo_id = repo_id.strip()
        if not clean_repo_id:
            raise ValueError("repo_id is required")
        if not self._has_tables("GraphNode"):
            return self._create_native_project_marker(clean_repo_id, display_name=display_name)
        rows = self.query_csv(
            f"""
MATCH (n:GraphNode)
WHERE n.primary_label = "Project"
  AND n.repo_id = "{self._escape(clean_repo_id)}"
RETURN n.node_id AS node_id,
       n.properties_json AS properties_json
LIMIT 1;
"""
        )
        now = datetime.now(timezone.utc).isoformat()
        if rows:
            props = _loads_json_object(rows[0].get("properties_json", ""))
            props["display_name"] = display_name or props.get("display_name")
            props["updated_at"] = now
            self.execute(
                f"""
MATCH (n:GraphNode)
WHERE n.node_id = "{self._escape(rows[0].get("node_id", ""))}"
SET n.name = "{self._escape(display_name or clean_repo_id)}",
    n.text = "{self._escape(display_name or clean_repo_id)}",
    n.properties_json = "{self._escape(json.dumps(props, sort_keys=True))}";
"""
            )
            return {"repo_id": clean_repo_id, "display_name": props.get("display_name"), "created": False}

        props = {
            "repo_id": clean_repo_id,
            "display_name": display_name,
            "created_at": now,
            "updated_at": now,
            "ladybug_native_write": True,
        }
        node_id = f"ladybug:project:{uuid4()}"
        self.execute(
            f"""
CREATE (n:GraphNode {{
  node_id: "{self._escape(node_id)}",
  primary_label: "Project",
  labels: "Project",
  repo_id: "{self._escape(clean_repo_id)}",
  project_id: "",
  account_id: "",
  name: "{self._escape(display_name or clean_repo_id)}",
  path: "",
  qualified_name: "{self._escape(clean_repo_id)}",
  text: "{self._escape(display_name or clean_repo_id)}",
  content: "",
  properties_json: "{self._escape(json.dumps(props, sort_keys=True))}"
}});
"""
        )
        return {"repo_id": clean_repo_id, "display_name": display_name, "created": True}

    def get_file_dependencies(
        self,
        file_path: str,
        *,
        repo_id: str | None = None,
    ) -> dict[str, list[str]]:
        """Return direct ``IMPORTS`` dependencies for one file path."""

        normalized = self._normalize_path(file_path)
        if self._has_tables("File", "IMPORTS") and not self._has_tables("GraphNode"):
            return self._native_file_dependencies(normalized, repo_id=repo_id)
        repo_clause = self._repo_clause("f", repo_id)
        imports = self.query_csv(
            f"""
MATCH (f:GraphNode)-[r:GraphRel]->(imported:GraphNode)
WHERE f.primary_label = "File"
  AND f.path = "{self._escape(normalized)}"
  {repo_clause}
  AND r.rel_type = "IMPORTS"
RETURN DISTINCT imported.path AS path
LIMIT 200;
"""
        )
        imported_by = self.query_csv(
            f"""
MATCH (dependent:GraphNode)-[r:GraphRel]->(f:GraphNode)
WHERE f.primary_label = "File"
  AND f.path = "{self._escape(normalized)}"
  {repo_clause}
  AND r.rel_type = "IMPORTS"
RETURN DISTINCT dependent.path AS path
LIMIT 200;
"""
        )
        return {
            "imports": sorted(row.get("path", "") for row in imports if row.get("path")),
            "imported_by": sorted(
                row.get("path", "") for row in imported_by if row.get("path")
            ),
        }

    def get_file_info(
        self,
        file_path: str,
        *,
        repo_id: str | None = None,
    ) -> dict[str, Any] | None:
        """Return file metadata plus defined functions/classes and imports."""

        normalized = self._normalize_path(file_path)
        if self._has_tables("File") and not self._has_tables("GraphNode"):
            return self._native_file_info(normalized, repo_id=repo_id)
        repo_clause = self._repo_clause("f", repo_id)
        rows = self.query_csv(
            f"""
MATCH (f:GraphNode)
WHERE f.primary_label = "File"
  AND f.path = "{self._escape(normalized)}"
  {repo_clause}
RETURN f.node_id AS node_id,
       f.name AS name,
       f.path AS path,
       f.repo_id AS repo_id,
       f.text AS text,
       f.properties_json AS properties_json
LIMIT 1;
"""
        )
        if not rows:
            return None

        defines = self.query_csv(
            f"""
MATCH (f:GraphNode)-[r:GraphRel]->(entity:GraphNode)
WHERE f.primary_label = "File"
  AND f.path = "{self._escape(normalized)}"
  {repo_clause}
  AND r.rel_type = "DEFINES"
RETURN DISTINCT entity.primary_label AS primary_label,
       entity.name AS name,
       entity.qualified_name AS qualified_name,
       entity.path AS path
LIMIT 500;
"""
        )
        deps = self.get_file_dependencies(normalized, repo_id=repo_id)
        file_props = _loads_json_object(rows[0].get("properties_json", ""))
        return {
            "file": rows[0],
            "properties": file_props,
            "functions": [
                row.get("name") or row.get("qualified_name")
                for row in defines
                if row.get("primary_label") == "Function"
            ],
            "classes": [
                row.get("name") or row.get("qualified_name")
                for row in defines
                if row.get("primary_label") == "Class"
            ],
            "imports": deps["imports"],
            "imported_by": deps["imported_by"],
        }

    def identify_impact(
        self,
        file_path: str,
        *,
        max_depth: int = 3,
        repo_id: str | None = None,
    ) -> dict[str, Any]:
        """Return files that directly or transitively import ``file_path``.

        Ladybug's compatibility schema stores every original relationship as
        ``GraphRel`` plus ``rel_type``. A Python BFS keeps this query portable
        and easy to inspect while we are still evaluating Ladybug traversal
        syntax and performance.
        """

        normalized = self._normalize_path(file_path)
        if self._has_tables("File", "IMPORTS") and not self._has_tables("GraphNode"):
            return self._native_identify_impact(normalized, max_depth=max_depth, repo_id=repo_id)
        seen = {normalized}
        frontier = {normalized}
        affected: list[dict[str, Any]] = []
        for depth in range(1, max(1, int(max_depth)) + 1):
            next_frontier: set[str] = set()
            for path in sorted(frontier):
                rows = self.query_csv(
                    f"""
MATCH (dependent:GraphNode)-[r:GraphRel]->(f:GraphNode)
WHERE f.primary_label = "File"
  AND f.path = "{self._escape(path)}"
  {self._repo_clause("f", repo_id)}
  AND r.rel_type = "IMPORTS"
RETURN DISTINCT dependent.path AS path
LIMIT 500;
"""
                )
                for row in rows:
                    dependent_path = row.get("path", "")
                    if not dependent_path or dependent_path in seen:
                        continue
                    seen.add(dependent_path)
                    next_frontier.add(dependent_path)
                    affected.append(
                        {
                            "path": dependent_path,
                            "depth": depth,
                            "impact_type": "dependents",
                        }
                    )
            frontier = next_frontier
            if not frontier:
                break
        return {"affected_files": affected, "total_count": len(affected)}

    def trace_execution_path(
        self,
        *,
        start_symbol: str,
        repo_id: str | None = None,
        max_depth: int = 2,
        force_refresh: bool = False,
    ) -> dict[str, Any]:
        """Trace one function through Ladybug-native JIT call-edge cache.

        The hosted MCP app prefers a graph object's direct
        ``trace_execution_path`` method when it exists. For Ladybug, that method
        delegates to the shared :class:`TraceExecutionService` after providing
        the same native lookup/cache methods that the Neo4j graph builder has.
        If extraction credentials are unavailable, the service raises and the
        caller returns the concrete failure instead of inventing edges.
        """

        if not self._has_tables("Function"):
            return self._trace_execution_path_without_jit(
                start_symbol=start_symbol,
                repo_id=repo_id,
                max_depth=max_depth,
                force_refresh=force_refresh,
                reason="compatibility GraphNode snapshots do not expose native Function rows for JIT tracing.",
            )
        from agentic_memory.trace.service import TraceExecutionService

        try:
            service = TraceExecutionService(graph=self)
        except ValueError as exc:
            return self._trace_execution_path_without_jit(
                start_symbol=start_symbol,
                repo_id=repo_id,
                max_depth=max_depth,
                force_refresh=force_refresh,
                reason=str(exc),
            )
        return service.trace_execution_path(
            start_symbol=start_symbol,
            repo_id=repo_id,
            max_depth=max_depth,
            force_refresh=force_refresh,
        )

    def _trace_execution_path_without_jit(
        self,
        *,
        start_symbol: str,
        repo_id: str | None,
        max_depth: int,
        force_refresh: bool,
        reason: str,
    ) -> dict[str, Any]:
        """Return a truthful trace response when JIT extraction cannot run."""

        resolved_repo_id = repo_id or self.repo_id
        candidates = self.search(
            start_symbol,
            limit=10,
            primary_label="Function",
            repo_id=resolved_repo_id,
        )
        exact = [
            hit
            for hit in candidates
            if start_symbol in {hit.name, hit.qualified_name, f"{hit.path}:{hit.name}", f"{hit.path}:{hit.qualified_name}"}
        ]
        chosen = exact[0] if exact else candidates[0] if candidates else None
        diagnostics = {
            "backend": "ladybug",
            "jit_trace_cache": "unavailable",
            "force_refresh_ignored": bool(force_refresh),
            "requested_max_depth": max_depth,
            "note": reason,
        }
        if chosen is None:
            return {
                "status": "not_found",
                "start_symbol": start_symbol,
                "match_type": None,
                "candidates": [],
                "diagnostics": diagnostics,
                "traces": [],
                "total_edges": 0,
                "total_unresolved": 0,
            }
        root = {
            "signature": chosen.qualified_name or f"{chosen.path}:{chosen.name}",
            "qualified_name": chosen.qualified_name or chosen.name,
            "name": chosen.name,
            "path": chosen.path,
            "repo_id": chosen.repo_id,
        }
        return {
            "status": "resolved",
            "start_symbol": start_symbol,
            "root": root,
            "diagnostics": diagnostics,
            "max_depth": max(1, int(max_depth)),
            "cache_hits": 0,
            "cache_misses": 0,
            "traces": [
                {
                    "depth": 1,
                    "root_signature": root["signature"],
                    "root_qualified_name": root["qualified_name"],
                    "root_path": root["path"],
                    "cache_hit": False,
                    "edges": [],
                    "unresolved": [
                        {
                            "target_name": "*",
                            "reason": reason,
                            "evidence": "Ladybug returned no persisted JIT trace edges for this function.",
                        }
                    ],
                }
            ],
            "total_edges": 0,
            "total_unresolved": 1,
        }

    def get_git_file_history(
        self,
        file_path: str,
        *,
        limit: int = 20,
        repo_id: str | None = None,
    ) -> list[GitHistoryRow]:
        """Return commits that touched a file, reconstructed from graph rows."""

        normalized = self._normalize_path(file_path)
        if self._has_tables("GitCommit", "GitFileVersion", "TOUCHES") and not self._has_tables("GraphNode"):
            return self._native_git_file_history(normalized, limit=limit, repo_id=repo_id)
        rows = self.query_csv(
            f"""
MATCH (commit:GraphNode)-[r:GraphRel]->(file_version:GraphNode)
WHERE commit.primary_label = "GitCommit"
  AND file_version.primary_label = "GitFileVersion"
  AND file_version.path = "{self._escape(normalized)}"
  {self._repo_clause("commit", repo_id)}
  AND r.rel_type = "TOUCHES"
RETURN commit.properties_json AS commit_props,
       file_version.properties_json AS file_props
LIMIT {self._safe_limit(limit, max_limit=100)};
"""
        )
        history: list[GitHistoryRow] = []
        for row in rows:
            commit_props = _loads_json_object(row.get("commit_props", ""))
            file_props = _loads_json_object(row.get("file_props", ""))
            author = self._git_author_for_sha(str(commit_props.get("sha", "")))
            history.append(
                GitHistoryRow(
                    sha=str(commit_props.get("sha", "")),
                    committed_at=str(commit_props.get("committed_at", "")),
                    message_subject=str(commit_props.get("message_subject", "")),
                    message_body=str(commit_props.get("message_body", "")),
                    author_name=author.get("name_latest", ""),
                    author_email=author.get("email_norm", ""),
                    change_type=str(file_props.get("change_type", "")),
                    additions=_int_value(file_props.get("additions")),
                    deletions=_int_value(file_props.get("deletions")),
                )
            )
        return history

    def get_commit_context(
        self,
        sha: str,
        *,
        include_diff_stats: bool = True,
    ) -> dict[str, Any] | None:
        """Return one commit plus touched file stats from the Ladybug graph."""

        clean_sha = sha.strip()
        if not clean_sha:
            return None
        if self._has_tables("GitCommit") and not self._has_tables("GraphNode"):
            return self._native_commit_context(clean_sha, include_diff_stats=include_diff_stats)
        rows = self.query_csv(
            f"""
MATCH (commit:GraphNode)
WHERE commit.primary_label = "GitCommit"
  AND commit.properties_json CONTAINS "{self._escape(clean_sha)}"
RETURN commit.node_id AS node_id,
       commit.repo_id AS repo_id,
       commit.properties_json AS properties_json
LIMIT 20;
"""
        )
        match = None
        for row in rows:
            props = _loads_json_object(row.get("properties_json", ""))
            if str(props.get("sha", "")).startswith(clean_sha):
                match = {**props, "node_id": row.get("node_id", ""), "repo_id": row.get("repo_id", "")}
                break
        if match is None:
            return None
        author = self._git_author_for_sha(str(match.get("sha", "")))
        match["author_name"] = author.get("name_latest", "")
        match["author_email"] = author.get("email_norm", "")
        if include_diff_stats:
            match["files"] = [
                _loads_json_object(row.get("file_props", ""))
                for row in self.query_csv(
                    f"""
MATCH (commit:GraphNode)-[r:GraphRel]->(file_version:GraphNode)
WHERE commit.node_id = "{self._escape(match["node_id"])}"
  AND r.rel_type = "TOUCHES"
RETURN file_version.properties_json AS file_props
LIMIT 500;
"""
                )
            ]
        else:
            match["files"] = []
        return match

    def _native_search(
        self,
        query: str,
        *,
        limit: int,
        primary_label: str | None,
        primary_labels: list[str] | None,
        repo_id: str | None,
        project_id: str | None,
    ) -> list[GraphNodeHit]:
        """Search native domain tables while preserving ``GraphNodeHit`` output.

        A large amount of MCP and HTTP code expects the compact compatibility
        hit object even when the database is fully native. This method maps
        requested labels to native modules, runs the broad native search, and
        filters the normalized results by label.
        """

        requested = {label for label in (primary_labels or []) if label}
        if primary_label:
            requested.add(primary_label)
        label_to_module = {
            "Function": "code",
            "Class": "code",
            "File": "code",
            "Chunk": "code",
            "GitCommit": "git",
            "GitFileVersion": "git",
            "MemoryEntity": "memory",
            "ResearchReport": "research",
            "ResearchChunk": "research",
            "ResearchFinding": "research",
            "Report": "research",
            "Finding": "research",
            "ConversationSession": "conversation",
            "ConversationTurn": "conversation",
            "Turn": "conversation",
            "Project": "project",
        }
        modules = sorted({label_to_module.get(label, "") for label in requested} - {""})
        hits = self._native_search_all_memory(
            query,
            limit=max(limit * 4, limit),
            project_id=project_id,
            repo_id=repo_id,
            modules=modules or ["code", "research", "conversation", "memory", "git", "project"],
        )
        if requested:
            aliases = set(requested)
            if "Turn" in aliases:
                aliases.add("ConversationTurn")
            if "Report" in aliases:
                aliases.add("ResearchReport")
            if "Finding" in aliases:
                aliases.add("ResearchFinding")
            hits = [hit for hit in hits if hit.primary_label in aliases]
        return hits[: self._safe_limit(limit, max_limit=1000)]

    def _native_file_dependencies(self, normalized_path: str, *, repo_id: str | None) -> dict[str, list[str]]:
        """Return native ``IMPORTS`` relationships around one file path."""

        repo_filter = self._repo_clause("f", repo_id)
        imports = self.query_csv(
            f"""
MATCH (f:File)-[:IMPORTS]->(imported:File)
WHERE f.path = "{self._escape(normalized_path)}"
  {repo_filter}
RETURN DISTINCT imported.path AS path
LIMIT 200;
"""
        )
        imported_by = self.query_csv(
            f"""
MATCH (dependent:File)-[:IMPORTS]->(f:File)
WHERE f.path = "{self._escape(normalized_path)}"
  {repo_filter}
RETURN DISTINCT dependent.path AS path
LIMIT 200;
"""
        )
        return {
            "imports": sorted(row.get("path", "") for row in imports if row.get("path")),
            "imported_by": sorted(row.get("path", "") for row in imported_by if row.get("path")),
        }

    def _native_file_info(self, normalized_path: str, *, repo_id: str | None) -> dict[str, Any] | None:
        """Return one native file plus its definitions and import edges."""

        repo_filter = self._repo_clause("f", repo_id)
        rows = self.query_csv(
            f"""
MATCH (f:File)
WHERE f.path = "{self._escape(normalized_path)}"
  {repo_filter}
RETURN f.id AS node_id,
       f.name AS name,
       f.path AS path,
       f.repo_id AS repo_id,
       f.text AS text,
       f.properties_json AS properties_json
LIMIT 1;
"""
        )
        if not rows:
            return None
        defines: list[dict[str, str]] = []
        if self._has_tables("DEFINES", "Function"):
            defines.extend(
                self.query_csv(
                    f"""
MATCH (f:File)-[:DEFINES]->(entity:Function)
WHERE f.path = "{self._escape(normalized_path)}"
  {repo_filter}
RETURN "Function" AS primary_label,
       entity.name AS name,
       entity.qualified_name AS qualified_name,
       entity.path AS path
LIMIT 500;
"""
                )
            )
        if self._has_tables("DEFINES", "Class"):
            defines.extend(
                self.query_csv(
                    f"""
MATCH (f:File)-[:DEFINES]->(entity:Class)
WHERE f.path = "{self._escape(normalized_path)}"
  {repo_filter}
RETURN "Class" AS primary_label,
       entity.name AS name,
       entity.qualified_name AS qualified_name,
       entity.path AS path
LIMIT 500;
"""
                )
            )
        deps = self._native_file_dependencies(normalized_path, repo_id=repo_id) if self._has_tables("IMPORTS") else {"imports": [], "imported_by": []}
        return {
            "file": rows[0],
            "properties": _loads_json_object(rows[0].get("properties_json", "")),
            "functions": [
                row.get("name") or row.get("qualified_name")
                for row in defines
                if row.get("primary_label") == "Function"
            ],
            "classes": [
                row.get("name") or row.get("qualified_name")
                for row in defines
                if row.get("primary_label") == "Class"
            ],
            "imports": deps["imports"],
            "imported_by": deps["imported_by"],
        }

    def _native_identify_impact(self, normalized_path: str, *, max_depth: int, repo_id: str | None) -> dict[str, Any]:
        """Walk reverse native ``IMPORTS`` edges to estimate file impact."""

        seen = {normalized_path}
        frontier = {normalized_path}
        affected: list[dict[str, Any]] = []
        for depth in range(1, max(1, int(max_depth)) + 1):
            next_frontier: set[str] = set()
            for path in sorted(frontier):
                rows = self.query_csv(
                    f"""
MATCH (dependent:File)-[:IMPORTS]->(f:File)
WHERE f.path = "{self._escape(path)}"
  {self._repo_clause("f", repo_id)}
RETURN DISTINCT dependent.path AS path
LIMIT 500;
"""
                )
                for row in rows:
                    dependent_path = row.get("path", "")
                    if not dependent_path or dependent_path in seen:
                        continue
                    seen.add(dependent_path)
                    next_frontier.add(dependent_path)
                    affected.append({"path": dependent_path, "depth": depth, "impact_type": "dependents"})
            frontier = next_frontier
            if not frontier:
                break
        return {"affected_files": affected, "total_count": len(affected)}

    def _native_git_file_history(self, normalized_path: str, *, limit: int, repo_id: str | None) -> list[GitHistoryRow]:
        """Return native commit/file history rows."""

        rows = self.query_csv(
            f"""
MATCH (commit:GitCommit)-[:TOUCHES]->(file_version:GitFileVersion)
WHERE file_version.path = "{self._escape(normalized_path)}"
  {self._repo_clause("commit", repo_id)}
RETURN commit.sha AS sha,
       commit.committed_at AS committed_at,
       commit.message_subject AS message_subject,
       commit.message_body AS message_body,
       file_version.change_type AS change_type,
       file_version.additions AS additions,
       file_version.deletions AS deletions
LIMIT {self._safe_limit(limit, max_limit=100)};
"""
        )
        history: list[GitHistoryRow] = []
        for row in rows:
            author = self._native_git_author_for_sha(str(row.get("sha", "")))
            history.append(
                GitHistoryRow(
                    sha=str(row.get("sha", "")),
                    committed_at=str(row.get("committed_at", "")),
                    message_subject=str(row.get("message_subject", "")),
                    message_body=str(row.get("message_body", "")),
                    author_name=str(author.get("name_latest", "")),
                    author_email=str(author.get("email_norm", "")),
                    change_type=str(row.get("change_type", "")),
                    additions=_int_value(row.get("additions")),
                    deletions=_int_value(row.get("deletions")),
                )
            )
        return history

    def _native_commit_context(self, sha: str, *, include_diff_stats: bool) -> dict[str, Any] | None:
        """Return one native commit plus touched-file stats."""

        rows = self.query_csv(
            f"""
MATCH (commit:GitCommit)
WHERE commit.sha CONTAINS "{self._escape(sha)}"
RETURN commit.id AS node_id,
       commit.repo_id AS repo_id,
       commit.sha AS sha,
       commit.committed_at AS committed_at,
       commit.message_subject AS message_subject,
       commit.message_body AS message_body,
       commit.properties_json AS properties_json
LIMIT 20;
"""
        )
        match = None
        for row in rows:
            if str(row.get("sha", "")).startswith(sha):
                props = _loads_json_object(row.get("properties_json", ""))
                match = {**props, **row}
                break
        if match is None:
            return None
        author = self._native_git_author_for_sha(str(match.get("sha", "")))
        match["author_name"] = author.get("name_latest", "")
        match["author_email"] = author.get("email_norm", "")
        if include_diff_stats and self._has_tables("TOUCHES", "GitFileVersion"):
            match["files"] = self.query_csv(
                f"""
MATCH (commit:GitCommit)-[:TOUCHES]->(file_version:GitFileVersion)
WHERE commit.sha = "{self._escape(str(match.get("sha", "")))}"
RETURN file_version.path AS path,
       file_version.change_type AS change_type,
       file_version.additions AS additions,
       file_version.deletions AS deletions,
       file_version.properties_json AS properties_json
LIMIT 500;
"""
            )
        else:
            match["files"] = []
        return match

    def _native_git_author_for_sha(self, sha: str) -> dict[str, Any]:
        """Return the native author row attached to a commit SHA."""

        if not sha or not self._has_tables("AUTHORED_BY", "GitAuthor"):
            return {}
        rows = self.query_csv(
            f"""
MATCH (commit:GitCommit)-[:AUTHORED_BY]->(author:GitAuthor)
WHERE commit.sha = "{self._escape(sha)}"
RETURN author.name_latest AS name_latest,
       author.email_norm AS email_norm,
       author.properties_json AS properties_json
LIMIT 1;
"""
        )
        if not rows:
            return {}
        props = _loads_json_object(rows[0].get("properties_json", ""))
        return {**props, **rows[0]}

    def resolve_function_symbol(self, symbol: str, *, repo_id: str | None = None) -> dict[str, Any]:
        """Resolve a user-facing symbol to one native Ladybug ``Function`` row.

        The resolution contract mirrors the Neo4j graph builder so the shared
        JIT trace service can run unchanged: exact signature first, then unique
        qualified name, then unique short name. Ambiguous matches are returned
        as candidates instead of guessed.
        """

        resolved_repo_id = repo_id or self.repo_id
        if resolved_repo_id is None:
            raise ValueError("repo_id is required for function symbol resolution")
        normalized = str(symbol or "").strip()
        if not normalized:
            return {"status": "not_found", "match_type": "empty", "input": normalized, "candidates": []}

        def function_rows(where: str) -> list[dict[str, Any]]:
            rows = self.query_csv(
                f"""
MATCH (fn:Function)
WHERE fn.repo_id = "{self._escape(resolved_repo_id)}"
  AND {where}
RETURN fn.signature AS signature,
       fn.qualified_name AS qualified_name,
       fn.name AS name,
       fn.path AS path,
       fn.properties_json AS properties_json
ORDER BY fn.path ASC, fn.signature ASC
LIMIT 50;
"""
            )
            return [self._native_function_candidate(row) for row in rows]

        normalized_signature = normalized.replace("\\", "/")
        exact = function_rows(f'fn.signature = "{self._escape(normalized_signature)}"')
        if exact:
            return {"status": "resolved", "match_type": "signature", "input": normalized, "candidate": exact[0]}

        qualified_rows = function_rows(f'fn.qualified_name = "{self._escape(normalized)}"')
        if len(qualified_rows) == 1:
            return {"status": "resolved", "match_type": "qualified_name", "input": normalized, "candidate": qualified_rows[0]}
        if len(qualified_rows) > 1:
            return {"status": "ambiguous", "match_type": "qualified_name", "input": normalized, "candidates": qualified_rows}

        name_rows = function_rows(f'fn.name = "{self._escape(normalized)}"')
        if len(name_rows) == 1:
            return {"status": "resolved", "match_type": "name", "input": normalized, "candidate": name_rows[0]}
        if len(name_rows) > 1:
            return {"status": "ambiguous", "match_type": "name", "input": normalized, "candidates": name_rows}
        return {"status": "not_found", "match_type": "none", "input": normalized, "candidates": []}

    def get_function_trace_context(self, signature: str, *, repo_id: str | None = None) -> dict[str, Any] | None:
        """Return deterministic native code context for one JIT trace root."""

        resolved_repo_id = repo_id or self.repo_id
        if resolved_repo_id is None:
            raise ValueError("repo_id is required for trace context lookup")
        root_rows = self.query_csv(
            f"""
MATCH (fn:Function)
WHERE fn.repo_id = "{self._escape(resolved_repo_id)}"
  AND fn.signature = "{self._escape(signature)}"
RETURN fn.id AS id,
       fn.signature AS signature,
       fn.qualified_name AS qualified_name,
       fn.name AS name,
       fn.path AS path,
       fn.text AS code,
       fn.properties_json AS properties_json
LIMIT 1;
"""
        )
        if not root_rows:
            return None
        root = self._native_function_candidate(root_rows[0])
        root["code"] = root_rows[0].get("code", "")
        root["file_ohash"] = self._native_file_ohash(root["path"], repo_id=resolved_repo_id)
        deps = self._native_file_dependencies(str(root["path"]), repo_id=resolved_repo_id) if self._has_tables("IMPORTS") else {"imports": [], "imported_by": []}
        root["imports"] = deps["imports"]
        root["imported_by"] = deps["imported_by"]

        sibling_rows = self.query_csv(
            f"""
MATCH (file:File)-[:DEFINES]->(fn:Function)
WHERE file.repo_id = "{self._escape(resolved_repo_id)}"
  AND file.path = "{self._escape(str(root["path"]))}"
RETURN fn.signature AS signature,
       fn.qualified_name AS qualified_name,
       fn.name AS name,
       fn.path AS path,
       fn.properties_json AS properties_json
ORDER BY fn.signature ASC
LIMIT 500;
"""
        )
        class_rows = self.query_csv(
            f"""
MATCH (file:File)-[:DEFINES]->(cls:Class)
WHERE file.repo_id = "{self._escape(resolved_repo_id)}"
  AND file.path = "{self._escape(str(root["path"]))}"
RETURN cls.qualified_name AS qualified_name,
       cls.name AS name
ORDER BY cls.qualified_name ASC
LIMIT 200;
"""
        ) if self._has_tables("Class") else []
        candidate_paths = {str(root["path"]), *[str(path) for path in deps["imports"] if path]}
        candidate_path_clause = " OR ".join(
            f'file.path = "{self._escape(path)}"' for path in sorted(candidate_paths)
        )
        candidate_rows = self.query_csv(
            f"""
MATCH (file:File)-[:DEFINES]->(fn:Function)
WHERE file.repo_id = "{self._escape(resolved_repo_id)}"
  AND ({candidate_path_clause or 'file.path = ""'})
RETURN file.path AS path,
       fn.signature AS signature,
       fn.qualified_name AS qualified_name,
       fn.name AS name,
       fn.properties_json AS properties_json
ORDER BY file.path ASC, fn.signature ASC
LIMIT 1000;
"""
        )
        return {
            "root": root,
            "siblings": [self._native_function_candidate(row) for row in sibling_rows],
            "classes": class_rows,
            "candidate_functions": [self._native_function_candidate(row) for row in candidate_rows],
        }

    def get_cached_jit_trace(self, root_signature: str, *, repo_id: str | None = None) -> dict[str, Any] | None:
        """Return a native cached JIT trace when the root file hash still matches."""

        resolved_repo_id = repo_id or self.repo_id
        if resolved_repo_id is None:
            raise ValueError("repo_id is required for JIT trace cache lookup")
        if not self._has_tables("CodeTraceRun"):
            return None
        rows = self.query_csv(
            f"""
MATCH (trace:CodeTraceRun)
WHERE trace.repo_id = "{self._escape(resolved_repo_id)}"
  AND trace.root_signature = "{self._escape(root_signature)}"
  AND trace.status = "completed"
RETURN trace.id AS id,
       trace.trace_id AS trace_id,
       trace.root_signature AS root_signature,
       trace.root_file_ohash AS root_file_ohash,
       trace.model AS model,
       trace.max_depth AS max_depth,
       trace.created_at AS created_at,
       trace.unresolved_json AS unresolved_json
LIMIT 1;
"""
        )
        if not rows:
            return None
        trace = rows[0]
        context = self.get_function_trace_context(root_signature, repo_id=resolved_repo_id)
        current_hash = ((context or {}).get("root") or {}).get("file_ohash")
        if current_hash and trace.get("root_file_ohash") and current_hash != trace.get("root_file_ohash"):
            return None
        edges: list[dict[str, Any]] = []
        for rel_type in ("JIT_CALLS_DIRECT", "JIT_CALLS_CALLBACK", "JIT_MESSAGE_FLOW"):
            if not self._has_tables(rel_type):
                continue
            edges.extend(self._native_jit_edges(root_signature, trace_id=str(trace.get("trace_id") or ""), rel_type=rel_type, repo_id=resolved_repo_id))
        try:
            unresolved = json.loads(trace.get("unresolved_json") or "[]")
        except json.JSONDecodeError:
            unresolved = []
        return {**trace, "edges": edges, "unresolved": unresolved}

    def store_jit_trace_result(
        self,
        *,
        repo_id: str,
        root_signature: str,
        root_file_ohash: str,
        trace_id: str,
        model: str,
        max_depth: int,
        edges: list[dict[str, Any]],
        unresolved: list[dict[str, Any]],
    ) -> None:
        """Persist one native JIT trace cache and its inferred edge rows."""

        self._require_writes()
        self._ensure_native_trace_schema()
        now = datetime.now(timezone.utc).isoformat()
        self.execute(
            f"""
MATCH (trace:CodeTraceRun)
WHERE trace.repo_id = "{self._escape(repo_id)}"
  AND trace.root_signature = "{self._escape(root_signature)}"
DETACH DELETE trace;
"""
        )
        for rel_type in ("JIT_CALLS_DIRECT", "JIT_CALLS_CALLBACK", "JIT_MESSAGE_FLOW"):
            self.execute(
                f"""
MATCH (caller:Function)-[r:{rel_type}]->(callee:Function)
WHERE caller.repo_id = "{self._escape(repo_id)}"
  AND caller.signature = "{self._escape(root_signature)}"
DELETE r;
"""
            )
        trace_row_id = f"ladybug:trace:{trace_id}"
        self.execute(
            f"""
CREATE (trace:CodeTraceRun {{
  id: "{self._escape(trace_row_id)}",
  repo_id: "{self._escape(repo_id)}",
  root_signature: "{self._escape(root_signature)}",
  root_file_ohash: "{self._escape(root_file_ohash)}",
  trace_id: "{self._escape(trace_id)}",
  model: "{self._escape(model)}",
  max_depth: {int(max_depth)},
  status: "completed",
  unresolved_json: "{self._escape(json.dumps(unresolved, sort_keys=True))}",
  created_at: "{self._escape(now)}",
  properties_json: "{self._escape(json.dumps({"source": "jit_trace"}, sort_keys=True))}"
}});
"""
        )
        self.execute(
            f"""
MATCH (trace:CodeTraceRun), (root:Function)
WHERE trace.id = "{self._escape(trace_row_id)}"
  AND root.repo_id = "{self._escape(repo_id)}"
  AND root.signature = "{self._escape(root_signature)}"
CREATE (trace)-[:TRACES_ROOT {{
  properties_json: "{self._escape(json.dumps({"trace_id": trace_id}, sort_keys=True))}"
}}]->(root);
"""
        )
        for edge in edges:
            rel_type = str(edge.get("relationship_type") or "JIT_CALLS_DIRECT")
            if rel_type not in {"JIT_CALLS_DIRECT", "JIT_CALLS_CALLBACK", "JIT_MESSAGE_FLOW"}:
                continue
            props = {
                "trace_id": trace_id,
                "root_signature": root_signature,
                "source": "jit_trace",
                "edge_type": edge.get("edge_type") or "",
                "confidence": float(edge.get("confidence") or 0.0),
                "rationale": edge.get("rationale") or "",
                "evidence": edge.get("evidence") or "",
                "model": model,
                "root_file_ohash": root_file_ohash,
                "created_at": now,
            }
            self.execute(
                f"""
MATCH (caller:Function), (callee:Function)
WHERE caller.repo_id = "{self._escape(repo_id)}"
  AND caller.signature = "{self._escape(root_signature)}"
  AND callee.repo_id = "{self._escape(repo_id)}"
  AND callee.signature = "{self._escape(str(edge.get("callee_signature") or ""))}"
CREATE (caller)-[:{rel_type} {{
  trace_id: "{self._escape(trace_id)}",
  edge_type: "{self._escape(str(edge.get("edge_type") or ""))}",
  confidence: "{self._escape(str(float(edge.get("confidence") or 0.0)))}",
  rationale: "{self._escape(str(edge.get("rationale") or ""))}",
  evidence: "{self._escape(str(edge.get("evidence") or ""))}",
  model: "{self._escape(model)}",
  root_signature: "{self._escape(root_signature)}",
  root_file_ohash: "{self._escape(root_file_ohash)}",
  properties_json: "{self._escape(json.dumps(props, sort_keys=True))}",
  created_at: "{self._escape(now)}"
}}]->(callee);
"""
            )

    def get_call_diagnostics(self, *, repo_id: str | None = None, high_confidence_threshold: float = 0.9) -> dict[str, Any]:
        """Summarize native static and JIT call-edge coverage for one repo."""

        resolved_repo_id = repo_id or self.repo_id
        if resolved_repo_id is None:
            raise ValueError("repo_id is required for call diagnostics")
        total_functions = _int_value(
            self._single_value(
                f'MATCH (fn:Function) WHERE fn.repo_id = "{self._escape(resolved_repo_id)}" RETURN count(fn) AS count;',
                "count",
            )
        )
        static_edges = self._native_rel_count("CALLS", repo_id=resolved_repo_id) if self._has_tables("CALLS") else 0
        jit_counts = {
            rel_type: self._native_rel_count(rel_type, repo_id=resolved_repo_id)
            for rel_type in ("JIT_CALLS_DIRECT", "JIT_CALLS_CALLBACK", "JIT_MESSAGE_FLOW")
            if self._has_tables(rel_type)
        }
        total_jit_edges = sum(jit_counts.values())
        functions_with_calls = _int_value(
            self._single_value(
                f"""
MATCH (caller:Function)-[:CALLS]->(callee:Function)
WHERE caller.repo_id = "{self._escape(resolved_repo_id)}"
RETURN count(DISTINCT caller) AS count;
""",
                "count",
            )
        ) if self._has_tables("CALLS") else 0
        return {
            "repo_id": resolved_repo_id,
            "backend": "ladybug",
            "high_confidence_threshold": float(high_confidence_threshold),
            "total_functions": total_functions,
            "functions_with_calls": functions_with_calls,
            "functions_without_calls": max(total_functions - functions_with_calls, 0),
            "function_coverage_ratio": functions_with_calls / total_functions if total_functions else 0.0,
            "total_call_edges": static_edges,
            "high_confidence_edges": 0,
            "high_confidence_ratio": 0.0,
            "files_with_functions": _int_value(self._single_value(f'MATCH (f:File) WHERE f.repo_id = "{self._escape(resolved_repo_id)}" RETURN count(f) AS count;', "count")),
            "files_with_call_edges": 0,
            "files_with_analyzer_edges": 0,
            "files_with_analyzer_attempts": 0,
            "files_with_drop_reasons": 0,
            "file_coverage_ratio": 0.0,
            "sources": [
                {"source": "static_calls", "edge_count": static_edges, "avg_confidence": 0.0},
                {"source": "jit_trace", "edge_count": total_jit_edges, "avg_confidence": 0.0},
            ],
            "drop_reasons": [],
            "analyzer_issues": [],
            "jit_trace_edges": total_jit_edges,
            "jit_trace_edge_types": jit_counts,
        }

    def _ensure_native_trace_schema(self) -> None:
        """Create native trace cache tables on first explicit trace write."""

        needed = {"CodeTraceRun", "TRACES_ROOT", "JIT_CALLS_DIRECT", "JIT_CALLS_CALLBACK", "JIT_MESSAGE_FLOW"}
        if needed.issubset(self._table_names()):
            return
        for statement in TRACE_SCHEMA.ddl:
            table_name = _table_name_from_create_statement(statement)
            if table_name and table_name in self._table_names():
                continue
            self.execute(statement)
            self._table_names_cache = None

    def _native_jit_edges(self, root_signature: str, *, trace_id: str, rel_type: str, repo_id: str) -> list[dict[str, Any]]:
        """Return cached native JIT edges for one relationship table."""

        rows = self.query_csv(
            f"""
MATCH (caller:Function)-[r:{rel_type}]->(callee:Function)
WHERE caller.repo_id = "{self._escape(repo_id)}"
  AND caller.signature = "{self._escape(root_signature)}"
  AND r.trace_id = "{self._escape(trace_id)}"
RETURN "{rel_type}" AS relationship_type,
       caller.signature AS caller_signature,
       callee.signature AS callee_signature,
       callee.qualified_name AS callee_qualified_name,
       callee.name AS callee_name,
       callee.path AS callee_path,
       r.edge_type AS edge_type,
       r.confidence AS confidence,
       r.rationale AS rationale,
       r.evidence AS evidence
ORDER BY callee.signature ASC
LIMIT 500;
"""
        )
        return rows

    def _native_rel_count(self, rel_type: str, *, repo_id: str) -> int:
        """Count native relationship rows whose caller belongs to ``repo_id``."""

        return _int_value(
            self._single_value(
                f"""
MATCH (caller:Function)-[r:{rel_type}]->(callee:Function)
WHERE caller.repo_id = "{self._escape(repo_id)}"
RETURN count(r) AS count;
""",
                "count",
            )
        )

    def _native_file_ohash(self, path: str, *, repo_id: str) -> str:
        """Return a stable file hash surrogate for native trace cache checks."""

        rows = self.query_csv(
            f"""
MATCH (f:File)
WHERE f.repo_id = "{self._escape(repo_id)}"
  AND f.path = "{self._escape(path)}"
RETURN f.properties_json AS properties_json,
       f.text AS text
LIMIT 1;
"""
        )
        if not rows:
            return ""
        props = _loads_json_object(rows[0].get("properties_json", ""))
        for key in ("ohash", "file_ohash", "content_hash", "hash"):
            if props.get(key):
                return str(props[key])
        import hashlib

        return hashlib.sha256(str(rows[0].get("text") or "").encode("utf-8")).hexdigest()

    @staticmethod
    def _native_function_candidate(row: dict[str, Any]) -> dict[str, Any]:
        """Normalize one native function row to trace-service candidate shape."""

        props = _loads_json_object(str(row.get("properties_json") or ""))
        path = str(row.get("path") or props.get("path") or "")
        qualified_name = str(row.get("qualified_name") or props.get("qualified_name") or row.get("name") or "")
        signature = str(row.get("signature") or props.get("signature") or f"{path}:{qualified_name}")
        return {
            "signature": signature,
            "qualified_name": qualified_name,
            "name": str(row.get("name") or props.get("name") or qualified_name),
            "parent_class": str(props.get("parent_class") or ""),
            "path": path,
        }

    def search_research_native(
        self,
        *,
        query: str,
        limit: int,
        project_id: str | None = None,
        account_id: str | None = None,
        embedding: list[float] | None = None,
    ) -> list[dict[str, Any]]:
        """Search first-class Ladybug research tables for hosted/MCP routes.

        Neo4j-backed research search starts with a vector candidate window.
        Native Ladybug keeps that same logical flow by querying vector indexes
        on ``ResearchChunk`` and ``ResearchFinding`` when an embedding is
        available, then filling any remaining slots with deterministic lexical
        results. Returned rows use the same field names as the Neo4j baseline
        stage so reranking and unified result formatting stay unchanged.
        """

        safe_limit = self._safe_limit(limit, max_limit=1000)
        rows = self._native_research_lexical_rows(
            query=query,
            limit=safe_limit,
            project_id=project_id,
            account_id=account_id,
        )
        if len(rows) < safe_limit and _is_valid_vector(embedding or []):
            rows.extend(
                self._native_vector_memory_rows(
                    table="ResearchChunk",
                    index_name="research_chunk_embedding_index",
                    query_vector=list(embedding or []),
                    limit=safe_limit,
                    project_id=project_id,
                    account_id=account_id,
                )
            )
            rows.extend(
                self._native_vector_memory_rows(
                    table="ResearchFinding",
                    index_name="research_finding_embedding_index",
                    query_vector=list(embedding or []),
                    limit=safe_limit,
                    project_id=project_id,
                    account_id=account_id,
                )
            )
        return self._dedupe_ranked_rows(rows, key_fields=("source_id", "text"), limit=safe_limit)

    def search_conversation_native(
        self,
        *,
        query: str,
        limit: int,
        project_id: str | None = None,
        account_id: str | None = None,
        role: str | None = None,
        embedding: list[float] | None = None,
    ) -> list[dict[str, Any]]:
        """Search first-class Ladybug conversation turns for MCP routes."""

        safe_limit = self._safe_limit(limit, max_limit=1000)
        rows = self._native_conversation_lexical_rows(
            query=query,
            limit=safe_limit,
            project_id=project_id,
            account_id=account_id,
            role=role,
        )
        if len(rows) < safe_limit and _is_valid_vector(embedding or []):
            rows.extend(
                self._native_vector_memory_rows(
                    table="ConversationTurn",
                    index_name="conversation_turn_embedding_index",
                    query_vector=list(embedding or []),
                    limit=safe_limit,
                    project_id=project_id,
                    account_id=account_id,
                    role=role,
                )
            )
        return self._dedupe_ranked_rows(rows, key_fields=("session_id", "turn_index", "content"), limit=safe_limit)

    def get_conversation_context_window_native(
        self,
        *,
        session_id: str,
        turn_index: int,
        account_id: str | None = None,
        project_id: str | None = None,
        as_of: str | None = None,
    ) -> list[dict[str, Any]]:
        """Fetch neighboring native ``ConversationTurn`` rows around a hit."""

        if not self._has_tables("ConversationTurn"):
            return []
        account_filter = f'AND t.account_id = "{self._escape(account_id)}"' if account_id else ""
        project_filter = f'AND t.project_id = "{self._escape(project_id)}"' if project_id else ""
        rows = self.query_csv(
            f"""
MATCH (t:ConversationTurn)
WHERE t.session_id = "{self._escape(session_id)}"
  AND (t.turn_index = {int(turn_index) - 1} OR t.turn_index = {int(turn_index) + 1})
  {account_filter}
  {project_filter}
RETURN t.session_id AS session_id,
       t.turn_index AS turn_index,
       t.role AS role,
       t.text AS content,
       t.project_id AS project_id,
       t.account_id AS account_id,
       t.properties_json AS properties_json
ORDER BY t.turn_index
LIMIT 2;
"""
        )
        window = [self._native_conversation_row_to_result(row, rank=index) for index, row in enumerate(rows, start=1)]
        return _filter_ladybug_rows_as_of(window, as_of)

    def get_conversation_turn_native(
        self,
        *,
        session_id: str,
        turn_index: int,
        account_id: str | None = None,
        project_id: str | None = None,
        as_of: str | None = None,
    ) -> dict[str, Any] | None:
        """Fetch one native ``ConversationTurn`` by temporal evidence id.

        SpacetimeDB temporal evidence stores conversation turns as
        ``sourceId = "<session_id>:<turn_index>"``. Neo4j hydration resolves that
        source id back into a turn row through Bolt. This method provides the
        equivalent Ladybug-native hydration path so public temporal retrieval can
        keep SpacetimeDB as the temporal engine while Ladybug owns the memory
        rows and embeddings.
        """

        if not self._has_tables("ConversationTurn"):
            return None
        account_filter = f'AND t.account_id = "{self._escape(account_id)}"' if account_id else ""
        project_filter = f'AND t.project_id = "{self._escape(project_id)}"' if project_id else ""
        rows = self.query_csv(
            f"""
MATCH (t:ConversationTurn)
WHERE t.session_id = "{self._escape(session_id)}"
  AND t.turn_index = {int(turn_index)}
  {account_filter}
  {project_filter}
RETURN t.id AS id,
       t.session_id AS session_id,
       t.turn_index AS turn_index,
       t.project_id AS project_id,
       t.account_id AS account_id,
       t.role AS role,
       t.text AS text,
       t.properties_json AS properties_json
LIMIT 1;
"""
        )
        if not rows:
            return None
        row = self._native_conversation_row_to_result(rows[0], rank=1)
        filtered = _filter_ladybug_rows_as_of([row], as_of)
        return filtered[0] if filtered else None

    def _native_vector_memory_rows(
        self,
        *,
        table: str,
        index_name: str,
        query_vector: list[float],
        limit: int,
        project_id: str | None,
        account_id: str | None,
        role: str | None = None,
    ) -> list[dict[str, Any]]:
        """Query one native vector index and normalize rows by domain."""

        if not self._has_tables(table):
            return []
        vector_literal = _vector_literal(query_vector)
        safe_limit = self._safe_limit(limit, max_limit=1000)
        if table == "ConversationTurn":
            return self._native_conversation_vector_rows(
                index_name=index_name,
                query_vector=query_vector,
                limit=safe_limit,
                project_id=project_id,
                account_id=account_id,
                role=role,
            )
        try:
            output = self._run_lbug(
                f"""
LOAD VECTOR;
CALL QUERY_VECTOR_INDEX(
  "{table}",
  "{index_name}",
  {vector_literal},
  {safe_limit},
  efs := 200
)
WITH node AS n, distance
RETURN n.id AS id,
       n.project_id AS project_id,
       n.account_id AS account_id,
       n.title AS title,
       n.text AS text,
       n.properties_json AS properties_json,
       distance AS distance;
""",
                read_only=True,
                timeout_seconds=self._vector_query_timeout_seconds(),
            )
        except RuntimeError:
            return []
        rows = self._parse_csv_output_from_header(
            output,
            "id,project_id,account_id,title,text,properties_json,distance",
        )
        normalized: list[dict[str, Any]] = []
        for rank, row in enumerate(rows, start=1):
            if project_id and row.get("project_id") != project_id:
                continue
            if account_id and row.get("account_id") != account_id:
                continue
            if role and row.get("role") != role:
                continue
            row["score"] = str(max(0.0, 1.0 - _float_value(row.get("distance"))))
            if table == "ConversationTurn":
                normalized.append(self._native_conversation_row_to_result(row, rank=rank))
            else:
                normalized.append(self._native_research_row_to_result(row, table=table, rank=rank))
        return normalized

    def _native_conversation_vector_rows(
        self,
        *,
        index_name: str,
        query_vector: list[float],
        limit: int,
        project_id: str | None,
        account_id: str | None,
        role: str | None,
    ) -> list[dict[str, Any]]:
        """Query the native conversation vector index with conversation fields."""

        vector_literal = _vector_literal(query_vector)
        try:
            output = self._run_lbug(
                f"""
LOAD VECTOR;
CALL QUERY_VECTOR_INDEX(
  "ConversationTurn",
  "{index_name}",
  {vector_literal},
  {limit},
  efs := 200
)
WITH node AS n, distance
RETURN n.id AS id,
       n.session_id AS session_id,
       n.turn_index AS turn_index,
       n.project_id AS project_id,
       n.account_id AS account_id,
       n.role AS role,
       n.text AS text,
       n.properties_json AS properties_json,
       distance AS distance;
""",
                read_only=True,
                timeout_seconds=self._vector_query_timeout_seconds(),
            )
        except RuntimeError:
            return []
        rows = self._parse_csv_output_from_header(
            output,
            "id,session_id,turn_index,project_id,account_id,role,text,properties_json,distance",
        )
        normalized: list[dict[str, Any]] = []
        for rank, row in enumerate(rows, start=1):
            if project_id and row.get("project_id") != project_id:
                continue
            if account_id and row.get("account_id") != account_id:
                continue
            if role and row.get("role") != role:
                continue
            row["score"] = str(max(0.0, 1.0 - _float_value(row.get("distance"))))
            normalized.append(self._native_conversation_row_to_result(row, rank=rank))
        return normalized

    def _native_research_lexical_rows(
        self,
        *,
        query: str,
        limit: int,
        project_id: str | None,
        account_id: str | None,
    ) -> list[dict[str, Any]]:
        """Return lexical fallback rows from research native tables."""

        predicate = self._native_text_search_predicate(
            alias="n",
            fields=("title", "text"),
            query=query,
        )
        if not predicate:
            return []
        project_filter = f'AND n.project_id = "{self._escape(project_id)}"' if project_id else ""
        account_filter = f'AND n.account_id = "{self._escape(account_id)}"' if account_id else ""
        rows: list[dict[str, Any]] = []
        for table in ("ResearchChunk", "ResearchFinding", "ResearchReport"):
            if not self._has_tables(table):
                continue
            for rank, row in enumerate(
                self.query_csv(
                    f"""
MATCH (n:{table})
WHERE ({predicate})
  {project_filter}
  {account_filter}
RETURN n.id AS id,
       n.project_id AS project_id,
       n.account_id AS account_id,
       n.title AS title,
       n.text AS text,
       n.properties_json AS properties_json
LIMIT {self._safe_limit(limit, max_limit=1000)};
"""
                ),
                start=1,
            ):
                row["score"] = str(1.0 / float(rank))
                rows.append(self._native_research_row_to_result(row, table=table, rank=rank))
        return rows

    def _native_conversation_lexical_rows(
        self,
        *,
        query: str,
        limit: int,
        project_id: str | None,
        account_id: str | None,
        role: str | None,
    ) -> list[dict[str, Any]]:
        """Return lexical fallback rows from native conversation turns."""

        predicate = self._native_text_search_predicate(
            alias="n",
            fields=("text", "role", "session_id"),
            query=query,
        )
        if not predicate or not self._has_tables("ConversationTurn"):
            return []
        project_filter = f'AND n.project_id = "{self._escape(project_id)}"' if project_id else ""
        account_filter = f'AND n.account_id = "{self._escape(account_id)}"' if account_id else ""
        role_filter = f'AND n.role = "{self._escape(role)}"' if role else ""
        rows = self.query_csv(
            f"""
MATCH (n:ConversationTurn)
WHERE ({predicate})
  {project_filter}
  {account_filter}
  {role_filter}
RETURN n.id AS id,
       n.session_id AS session_id,
       n.turn_index AS turn_index,
       n.project_id AS project_id,
       n.account_id AS account_id,
       n.role AS role,
       n.text AS text,
       n.properties_json AS properties_json
LIMIT {self._safe_limit(limit, max_limit=1000)};
"""
        )
        normalized: list[dict[str, Any]] = []
        for rank, row in enumerate(rows, start=1):
            row["score"] = str(1.0 / float(rank))
            normalized.append(self._native_conversation_row_to_result(row, rank=rank))
        return normalized

    def _native_text_search_predicate(
        self,
        *,
        alias: str,
        fields: tuple[str, ...],
        query: str,
    ) -> str:
        """Build an exact-phrase plus token-aware native lexical predicate.

        Ladybug native tables do not yet use the Neo4j full-text index. Matching
        only the complete prompt made natural reviewer searches such as
        ``What is the RailStack migration?`` miss rows that clearly contain
        ``RailStack``. This keeps the exact-phrase match and adds meaningful
        token matches across the same fields.
        """

        cleaned = query.strip()
        if not cleaned:
            return ""
        terms: list[str] = [cleaned]
        stopwords = {"what", "why", "the", "and", "about", "notes", "with", "that", "this"}
        for token in re.findall(r"[A-Za-z0-9][A-Za-z0-9._-]{2,}", cleaned):
            if token.lower() not in stopwords:
                terms.append(token)
        seen: set[str] = set()
        clauses: list[str] = []
        for term in terms:
            normalized = term.strip()
            key = normalized.lower()
            if not normalized or key in seen:
                continue
            seen.add(key)
            escaped = self._escape(normalized)
            clauses.extend(f'{alias}.{field} CONTAINS "{escaped}"' for field in fields)
        return " OR ".join(clauses)

    @staticmethod
    def _native_research_row_to_result(row: dict[str, Any], *, table: str, rank: int) -> dict[str, Any]:
        """Normalize one native research table row to hosted baseline shape."""

        props = _loads_json_object(str(row.get("properties_json") or ""))
        score = _float_value(row.get("score")) or 1.0 / float(rank)
        text = str(row.get("text") or "")
        title = str(row.get("title") or props.get("title") or "")
        return {
            "text": text,
            "source_agent": props.get("source_agent") or props.get("agent") or "ladybug",
            "research_question": props.get("research_question") or title,
            "confidence": props.get("confidence"),
            "source_key": props.get("source_key") or row.get("id"),
            "content_hash": props.get("content_hash") or row.get("id"),
            "account_id": row.get("account_id") or props.get("account_id"),
            "project_id": row.get("project_id") or props.get("project_id"),
            "ingested_at": props.get("ingested_at") or props.get("created_at") or props.get("timestamp"),
            "entities": props.get("entities") or [],
            "entity_types": props.get("entity_types") or [],
            "node_labels": [table],
            "score": score,
            "baseline_score": score,
            "temporal_score": None,
            "temporal_applied": False,
            "source_kind": "research_finding" if table == "ResearchFinding" else "research_chunk",
            "source_id": str(row.get("id") or props.get("content_hash") or text[:64]),
            "retrieval_backend": "ladybug_native",
        }

    @staticmethod
    def _native_conversation_row_to_result(row: dict[str, Any], *, rank: int) -> dict[str, Any]:
        """Normalize one native conversation row to MCP/HTTP search shape."""

        props = _loads_json_object(str(row.get("properties_json") or ""))
        score = _float_value(row.get("score")) or 1.0 / float(rank)
        return {
            "session_id": row.get("session_id") or props.get("session_id"),
            "turn_index": _int_value(row.get("turn_index")),
            "role": row.get("role") or props.get("role"),
            "content": row.get("content") or row.get("text") or props.get("content") or props.get("text") or "",
            "source_agent": props.get("source_agent") or props.get("agent"),
            "timestamp": props.get("timestamp") or props.get("created_at"),
            "ingested_at": props.get("ingested_at") or props.get("created_at") or props.get("timestamp"),
            "entities": props.get("entities") or [],
            "entity_types": props.get("entity_types") or [],
            "account_id": row.get("account_id") or props.get("account_id"),
            "project_id": row.get("project_id") or props.get("project_id"),
            "score": score,
            "baseline_score": score,
            "temporal_score": None,
            "temporal_applied": False,
            "retrieval_backend": "ladybug_native",
        }

    @staticmethod
    def _dedupe_ranked_rows(rows: list[dict[str, Any]], *, key_fields: tuple[str, ...], limit: int) -> list[dict[str, Any]]:
        """Deduplicate normalized result rows and sort by score descending."""

        seen: set[tuple[str, ...]] = set()
        deduped: list[dict[str, Any]] = []
        for row in rows:
            key = tuple(str(row.get(field) or "") for field in key_fields)
            if key in seen:
                continue
            seen.add(key)
            deduped.append(row)
        deduped.sort(
            key=lambda item: (
                -float(item.get("score", 0.0) or 0.0),
                str(item.get("source_id") or item.get("session_id") or ""),
            )
        )
        return deduped[:limit]

    def create_memory_entities(self, entities: list[dict[str, Any]]) -> dict[str, Any]:
        """Create agent-authored memory entity rows in Ladybug.

        This compatibility write path stores agent memory as ``GraphNode`` rows
        with ``primary_label = "MemoryEntity"``. It does not create arbitrary
        Ladybug node tables per entity type; that is deliberate because we need
        a single schema that can ingest the existing Neo4j graph snapshot.
        """

        self._require_writes()
        if self._has_native_memory_schema():
            return self._create_native_memory_entities(entities)

        created: list[str] = []
        skipped: list[str] = []
        for entity in entities:
            name = str(entity.get("name", "")).strip()
            if not name:
                raise ValueError("Each memory entity requires a non-empty name.")
            repo_id = str(entity.get("repo_id") or entity.get("project_id") or "").strip()
            if not repo_id:
                raise ValueError("Each memory entity requires repo_id or project_id.")
            entity_type = str(entity.get("entity_type") or entity.get("type") or "concept").strip()
            observations = [str(item).strip() for item in entity.get("observations", []) if str(item).strip()]
            observation_text = "\n".join(observations)
            existing = self._find_memory_entity(name=name, repo_id=repo_id)
            if existing:
                skipped.append(name)
                continue
            now = datetime.now(timezone.utc).isoformat()
            props = {
                "name": name,
                "type": entity_type,
                "entity_type": entity_type,
                "observations": observations,
                "observation_text": observation_text,
                "metadata_json": json.dumps(entity.get("metadata", {}), sort_keys=True),
                "repo_id": repo_id,
                "created_at": now,
                "updated_at": now,
                "ladybug_native_write": True,
            }
            node_id = f"ladybug:memory:{uuid4()}"
            self.execute(
                f"""
CREATE (n:GraphNode {{
  node_id: "{self._escape(node_id)}",
  primary_label: "MemoryEntity",
  labels: "MemoryEntity|{self._escape(entity_type)}",
  repo_id: "{self._escape(repo_id)}",
  project_id: "",
  account_id: "",
  name: "{self._escape(name)}",
  path: "",
  qualified_name: "{self._escape(name)}",
  text: "{self._escape(observation_text or name)}",
  content: "{self._escape(observation_text)}",
  properties_json: "{self._escape(json.dumps(props, sort_keys=True))}"
}});
"""
            )
            created.append(name)
        return {"count": len(created), "entity_names": created, "skipped_existing": skipped}

    def create_memory_relations(self, relations: list[dict[str, Any]]) -> dict[str, Any]:
        """Create typed ``GraphRel`` edges between MemoryEntity rows."""

        self._require_writes()
        if self._has_native_memory_schema():
            return self._create_native_memory_relations(relations)

        created: list[dict[str, str]] = []
        missing: list[dict[str, str]] = []
        for relation in relations:
            source = str(relation.get("from") or relation.get("source") or "").strip()
            target = str(relation.get("to") or relation.get("target") or "").strip()
            rel_type = str(
                relation.get("relation_type") or relation.get("type") or "RELATED_TO"
            ).strip()
            repo_id = str(relation.get("repo_id") or relation.get("project_id") or "").strip()
            if not source or not target or not repo_id:
                raise ValueError("Each relation requires from, to, and repo_id/project_id.")
            if not self._find_memory_entity(name=source, repo_id=repo_id) or not self._find_memory_entity(
                name=target, repo_id=repo_id
            ):
                missing.append({"from": source, "to": target, "relation_type": rel_type})
                continue
            props = {
                "relation_type": rel_type,
                "repo_id": repo_id,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "ladybug_native_write": True,
            }
            rel_id = f"ladybug:rel:{uuid4()}"
            self.execute(
                f"""
MATCH (source:GraphNode), (target:GraphNode)
WHERE source.primary_label = "MemoryEntity"
  AND target.primary_label = "MemoryEntity"
  AND source.repo_id = "{self._escape(repo_id)}"
  AND target.repo_id = "{self._escape(repo_id)}"
  AND source.name = "{self._escape(source)}"
  AND target.name = "{self._escape(target)}"
CREATE (source)-[:GraphRel {{
  rel_id: "{self._escape(rel_id)}",
  rel_type: "{self._escape(rel_type)}",
  properties_json: "{self._escape(json.dumps(props, sort_keys=True))}"
}}]->(target);
"""
            )
            created.append({"from": source, "to": target, "relation_type": rel_type})
        return {"count": len(created), "relations": created, "missing": missing}

    def add_memory_observations(self, observations: list[dict[str, Any]]) -> dict[str, Any]:
        """Append observations by rewriting the compatibility row properties."""

        self._require_writes()
        if self._has_native_memory_schema():
            return self._add_native_memory_observations(observations)

        updated: list[dict[str, Any]] = []
        missing: list[str] = []
        for item in observations:
            name = str(item.get("entity_name") or item.get("name") or "").strip()
            repo_id = str(item.get("repo_id") or item.get("project_id") or "").strip()
            contents = [str(value).strip() for value in item.get("contents", []) if str(value).strip()]
            if not name or not repo_id or not contents:
                raise ValueError("Each observation update requires entity_name, repo_id, and contents.")
            hit = self._find_memory_entity(name=name, repo_id=repo_id)
            if not hit:
                missing.append(name)
                continue
            props = hit.properties
            current = [str(value) for value in props.get("observations", [])]
            additions = [value for value in contents if value not in current]
            props["observations"] = current + additions
            props["observation_text"] = "\n".join(props["observations"])
            props["updated_at"] = datetime.now(timezone.utc).isoformat()
            text = props["observation_text"] or hit.text
            self.execute(
                f"""
MATCH (n:GraphNode)
WHERE n.node_id = "{self._escape(hit.node_id)}"
SET n.text = "{self._escape(text)}",
    n.content = "{self._escape(text)}",
    n.properties_json = "{self._escape(json.dumps(props, sort_keys=True))}";
"""
            )
            updated.append({"name": name, "added_count": len(additions), "observations": props["observations"]})
        return {"count": len(updated), "entities": updated, "missing_names": missing}

    def search_memory_nodes(
        self,
        query: str,
        *,
        limit: int = 10,
        repo_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Search explicit memory-entity rows in the compatibility graph.

        This mirrors the read side of the Neo4j memory graph tools closely
        enough for MCP callers to inspect Ladybug-written or migrated
        ``MemoryEntity`` rows without requiring a Neo4j driver.
        """

        if self._has_native_memory_schema():
            return self._search_native_memory_nodes(query, limit=limit, repo_id=repo_id)

        hits = self.search(
            query,
            limit=limit,
            primary_label="MemoryEntity",
            repo_id=repo_id,
        )
        rows: list[dict[str, Any]] = []
        for hit in hits:
            props = hit.properties
            rows.append(
                {
                    "name": hit.name,
                    "entity_type": props.get("entity_type") or props.get("type") or "MemoryEntity",
                    "observations": props.get("observations") or [],
                    "repo_id": hit.repo_id,
                    "project_id": hit.project_id,
                    "text": hit.text,
                    "metadata": props,
                }
            )
        return rows

    def delete_memory_entities(self, entity_names: list[str]) -> dict[str, Any]:
        """Delete MemoryEntity rows by name after explicit write opt-in."""

        self._require_writes()
        if self._has_native_memory_schema():
            return self._delete_native_memory_entities(entity_names)

        deleted: list[str] = []
        missing: list[str] = []
        for raw_name in entity_names:
            name = str(raw_name or "").strip()
            if not name:
                continue
            rows = self.search(name, limit=50, primary_label="MemoryEntity")
            matches = [hit for hit in rows if hit.name == name]
            if not matches:
                missing.append(name)
                continue
            for hit in matches:
                self.execute(
                    f"""
MATCH (n:GraphNode)
WHERE n.node_id = "{self._escape(hit.node_id)}"
DETACH DELETE n;
"""
                )
            deleted.append(name)
        return {"count": len(deleted), "deleted_names": deleted, "missing_names": missing}

    def delete_memory_relations(self, relations: list[dict[str, Any]]) -> dict[str, Any]:
        """Delete typed GraphRel edges between MemoryEntity rows."""

        self._require_writes()
        if self._has_native_memory_schema():
            return self._delete_native_memory_relations(relations)

        deleted: list[dict[str, str]] = []
        missing: list[dict[str, str]] = []
        for relation in relations:
            source = str(relation.get("from") or relation.get("source") or "").strip()
            target = str(relation.get("to") or relation.get("target") or "").strip()
            rel_type = str(relation.get("relation_type") or relation.get("type") or "RELATED_TO").strip()
            repo_id = str(relation.get("repo_id") or relation.get("project_id") or "").strip()
            if not source or not target:
                raise ValueError("Each relation delete requires from/source and to/target.")
            repo_filter = f'AND source.repo_id = "{self._escape(repo_id)}" AND target.repo_id = "{self._escape(repo_id)}"' if repo_id else ""
            existing = self.query_csv(
                f"""
MATCH (source:GraphNode)-[r:GraphRel]->(target:GraphNode)
WHERE source.primary_label = "MemoryEntity"
  AND target.primary_label = "MemoryEntity"
  AND source.name = "{self._escape(source)}"
  AND target.name = "{self._escape(target)}"
  AND r.rel_type = "{self._escape(rel_type)}"
  {repo_filter}
RETURN r.rel_id AS rel_id
LIMIT 1;
"""
            )
            if not existing:
                missing.append({"from": source, "to": target, "relation_type": rel_type})
                continue
            self.execute(
                f"""
MATCH (source:GraphNode)-[r:GraphRel]->(target:GraphNode)
WHERE source.primary_label = "MemoryEntity"
  AND target.primary_label = "MemoryEntity"
  AND source.name = "{self._escape(source)}"
  AND target.name = "{self._escape(target)}"
  AND r.rel_type = "{self._escape(rel_type)}"
  {repo_filter}
DELETE r;
"""
            )
            deleted.append({"from": source, "to": target, "relation_type": rel_type})
        return {"count": len(deleted), "relations": deleted, "missing": missing}

    def delete_memory_observations(self, observations: list[dict[str, Any]]) -> dict[str, Any]:
        """Remove selected observation strings from MemoryEntity property JSON."""

        self._require_writes()
        if self._has_native_memory_schema():
            return self._delete_native_memory_observations(observations)

        updated: list[dict[str, Any]] = []
        missing: list[str] = []
        for item in observations:
            name = str(item.get("entity_name") or item.get("name") or "").strip()
            repo_id = str(item.get("repo_id") or item.get("project_id") or "").strip()
            contents = [str(value).strip() for value in item.get("contents", []) if str(value).strip()]
            if not name or not repo_id or not contents:
                raise ValueError("Each observation delete requires entity_name, repo_id, and contents.")
            hit = self._find_memory_entity(name=name, repo_id=repo_id)
            if not hit:
                missing.append(name)
                continue
            props = hit.properties
            current = [str(value) for value in props.get("observations", [])]
            remaining = [value for value in current if value not in contents]
            props["observations"] = remaining
            props["observation_text"] = "\n".join(remaining)
            props["updated_at"] = datetime.now(timezone.utc).isoformat()
            self.execute(
                f"""
MATCH (n:GraphNode)
WHERE n.node_id = "{self._escape(hit.node_id)}"
SET n.text = "{self._escape(props["observation_text"] or hit.name)}",
    n.content = "{self._escape(props["observation_text"])}",
    n.properties_json = "{self._escape(json.dumps(props, sort_keys=True))}";
"""
            )
            updated.append({"name": name, "removed_count": len(current) - len(remaining), "observations": remaining})
        return {"count": len(updated), "entities": updated, "missing_names": missing}

    def read_memory_graph(self, *, limit: int = 200) -> dict[str, Any]:
        """Return a bounded snapshot of Ladybug memory entities and relations."""

        if self._has_native_memory_schema():
            return self._read_native_memory_graph(limit=limit)

        entity_rows = self.query_csv(
            f"""
MATCH (n:GraphNode)
WHERE n.primary_label = "MemoryEntity"
RETURN n.node_id AS node_id,
       n.primary_label AS primary_label,
       n.labels AS labels,
       n.name AS name,
       n.path AS path,
       n.qualified_name AS qualified_name,
       n.repo_id AS repo_id,
       n.project_id AS project_id,
       n.text AS text,
       n.properties_json AS properties_json
LIMIT {self._safe_limit(limit, max_limit=1000)};
"""
        )
        entities = []
        for row in entity_rows:
            hit = self._hit_from_row(row)
            props = hit.properties
            entities.append(
                {
                    "name": hit.name,
                    "entity_type": props.get("entity_type") or props.get("type") or "MemoryEntity",
                    "observations": props.get("observations") or [],
                    "repo_id": hit.repo_id,
                    "project_id": hit.project_id,
                }
            )
        relations = self.query_csv(
            f"""
MATCH (source:GraphNode)-[r:GraphRel]->(target:GraphNode)
WHERE source.primary_label = "MemoryEntity"
  AND target.primary_label = "MemoryEntity"
RETURN source.name AS source,
       target.name AS target,
       r.rel_type AS type,
       source.repo_id AS repo_id
LIMIT {self._safe_limit(limit, max_limit=1000)};
"""
        )
        return {
            "entities": entities,
            "relations": relations,
            "entity_count": len(entities),
            "relation_count": len(relations),
        }

    def backfill_memory_embeddings(self, *, limit: int = 100, only_missing: bool = True) -> dict[str, Any]:
        """Report that Ladybug memory embedding backfill is intentionally unsupported.

        Neo4j can mutate indexed vector properties in-place. The Ladybug spike
        stores vectors inside ``properties_json`` and has not proven concurrent
        rewrite safety, so backfill is kept as an explicit no-op rather than a
        silent success.
        """

        return {
            "status": "unsupported",
            "backend": "ladybug",
            "processed": 0,
            "limit": limit,
            "only_missing": only_missing,
            "message": "Ladybug memory embedding backfill is not implemented for the compatibility schema.",
        }

    def get_conversation_turn_by_source_id(self, source_id: str) -> dict[str, Any] | None:
        """Return one conversation turn by ``session_id:turn_index`` or node id.

        OpenClaw's read contract reuses the canonical ``source_id`` emitted by
        search. Neo4j stores ``session_id`` and ``turn_index`` as promoted node
        properties; in the Ladybug compatibility snapshot they may live inside
        ``properties_json``, so this helper hydrates and filters in Python.
        """

        session_id: str | None = None
        turn_index: int | None = None
        if ":" in source_id and not source_id.startswith("4:"):
            prefix, suffix = source_id.rsplit(":", 1)
            try:
                session_id = prefix
                turn_index = int(suffix)
            except ValueError:
                session_id = None
                turn_index = None

        if session_id is None:
            hit = self.get_node(source_id)
            if hit and hit.primary_label == "Turn":
                return _turn_hit_to_row(hit)
            return None

        rows = self.query_csv(
            f"""
MATCH (n:GraphNode)
WHERE n.primary_label = "Turn"
  AND n.properties_json CONTAINS "{self._escape(session_id)}"
RETURN n.node_id AS node_id,
       n.primary_label AS primary_label,
       n.labels AS labels,
       n.name AS name,
       n.path AS path,
       n.qualified_name AS qualified_name,
       n.repo_id AS repo_id,
       n.project_id AS project_id,
       n.text AS text,
       n.properties_json AS properties_json
LIMIT 200;
"""
        )
        for row in rows:
            hit = self._hit_from_row(row)
            props = hit.properties
            if str(props.get("session_id") or "") == session_id and _int_value(props.get("turn_index")) == turn_index:
                return _turn_hit_to_row(hit)
        return None

    def get_conversation_neighbors(
        self,
        *,
        session_id: str,
        turn_index: int,
    ) -> list[dict[str, Any]]:
        """Return immediate previous/next turns from Ladybug conversation rows."""

        rows = self.query_csv(
            f"""
MATCH (n:GraphNode)
WHERE n.primary_label = "Turn"
  AND n.properties_json CONTAINS "{self._escape(session_id)}"
RETURN n.node_id AS node_id,
       n.primary_label AS primary_label,
       n.labels AS labels,
       n.name AS name,
       n.path AS path,
       n.qualified_name AS qualified_name,
       n.repo_id AS repo_id,
       n.project_id AS project_id,
       n.text AS text,
       n.properties_json AS properties_json
LIMIT 500;
"""
        )
        neighbors: list[dict[str, Any]] = []
        wanted = {int(turn_index) - 1, int(turn_index) + 1}
        for row in rows:
            hit = self._hit_from_row(row)
            turn = _turn_hit_to_row(hit)
            if turn.get("session_id") == session_id and turn.get("turn_index") in wanted:
                neighbors.append(turn)
        return sorted(neighbors, key=lambda item: int(item.get("turn_index", 0)))

    def _has_native_memory_schema(self) -> bool:
        """Return whether native explicit-memory tables exist in this database.

        The Ladybug spike still needs to read old compatibility snapshots. This
        check lets memory CRUD prefer native ``MemoryEntity`` tables when a
        fresh database has them, while falling back to ``GraphNode`` rows for
        migrated snapshots.
        """

        if self._native_memory_schema_available is not None:
            return self._native_memory_schema_available
        try:
            rows = self.query_csv("CALL show_tables() RETURN name, type;")
        except RuntimeError:
            self._native_memory_schema_available = False
        else:
            names = {row.get("name") for row in rows}
            self._native_memory_schema_available = {
                "MemoryEntity",
                "MemoryEntityRelation",
            }.issubset(names)
        return self._native_memory_schema_available

    def _create_native_memory_entities(self, entities: list[dict[str, Any]]) -> dict[str, Any]:
        """Create explicit memory rows in native ``MemoryEntity`` table form."""

        created: list[str] = []
        skipped: list[str] = []
        for entity in entities:
            name = str(entity.get("name", "")).strip()
            if not name:
                raise ValueError("Each memory entity requires a non-empty name.")
            repo_id = str(entity.get("repo_id") or entity.get("project_id") or "").strip()
            if not repo_id:
                raise ValueError("Each memory entity requires repo_id or project_id.")
            if self._find_native_memory_entity(name=name, repo_id=repo_id):
                skipped.append(name)
                continue
            entity_type = str(entity.get("entity_type") or entity.get("type") or "concept").strip()
            observations = [str(item).strip() for item in entity.get("observations", []) if str(item).strip()]
            observation_text = "\n".join(observations)
            now = datetime.now(timezone.utc).isoformat()
            entity_id = f"ladybug:memory:{uuid4()}"
            self.execute(
                f"""
CREATE (n:MemoryEntity {{
  id: "{self._escape(entity_id)}",
  repo_id: "{self._escape(repo_id)}",
  project_id: "{self._escape(str(entity.get("project_id") or ""))}",
  account_id: "{self._escape(str(entity.get("account_id") or ""))}",
  name: "{self._escape(name)}",
  entity_type: "{self._escape(entity_type)}",
  observation_text: "{self._escape(observation_text)}",
  observations_json: "{self._escape(json.dumps(observations, sort_keys=True))}",
  metadata_json: "{self._escape(json.dumps(entity.get("metadata", {}), sort_keys=True))}",
  created_at: "{self._escape(now)}",
  updated_at: "{self._escape(now)}"
}});
"""
            )
            created.append(name)
        return {"count": len(created), "entity_names": created, "skipped_existing": skipped, "storage_mode": "native"}

    def _create_native_memory_relations(self, relations: list[dict[str, Any]]) -> dict[str, Any]:
        """Create native ``MemoryEntityRelation`` edges."""

        created: list[dict[str, str]] = []
        missing: list[dict[str, str]] = []
        for relation in relations:
            source = str(relation.get("from") or relation.get("source") or "").strip()
            target = str(relation.get("to") or relation.get("target") or "").strip()
            rel_type = str(relation.get("relation_type") or relation.get("type") or "RELATED_TO").strip()
            repo_id = str(relation.get("repo_id") or relation.get("project_id") or "").strip()
            if not source or not target or not repo_id:
                raise ValueError("Each relation requires from, to, and repo_id/project_id.")
            if not self._find_native_memory_entity(name=source, repo_id=repo_id) or not self._find_native_memory_entity(name=target, repo_id=repo_id):
                missing.append({"from": source, "to": target, "relation_type": rel_type})
                continue
            now = datetime.now(timezone.utc).isoformat()
            rel_id = f"ladybug:rel:{uuid4()}"
            props = {"relation_type": rel_type, "repo_id": repo_id, "created_at": now, "storage_mode": "native"}
            self.execute(
                f"""
MATCH (source:MemoryEntity), (target:MemoryEntity)
WHERE source.repo_id = "{self._escape(repo_id)}"
  AND target.repo_id = "{self._escape(repo_id)}"
  AND source.name = "{self._escape(source)}"
  AND target.name = "{self._escape(target)}"
CREATE (source)-[:MemoryEntityRelation {{
  rel_id: "{self._escape(rel_id)}",
  rel_type: "{self._escape(rel_type)}",
  repo_id: "{self._escape(repo_id)}",
  project_id: "{self._escape(str(relation.get("project_id") or ""))}",
  account_id: "{self._escape(str(relation.get("account_id") or ""))}",
  properties_json: "{self._escape(json.dumps(props, sort_keys=True))}",
  created_at: "{self._escape(now)}"
}}]->(target);
"""
            )
            created.append({"from": source, "to": target, "relation_type": rel_type})
        return {"count": len(created), "relations": created, "missing": missing, "storage_mode": "native"}

    def _add_native_memory_observations(self, observations: list[dict[str, Any]]) -> dict[str, Any]:
        """Append observations on native ``MemoryEntity`` rows."""

        updated: list[dict[str, Any]] = []
        missing: list[str] = []
        for item in observations:
            name = str(item.get("entity_name") or item.get("name") or "").strip()
            repo_id = str(item.get("repo_id") or item.get("project_id") or "").strip()
            contents = [str(value).strip() for value in item.get("contents", []) if str(value).strip()]
            if not name or not repo_id or not contents:
                raise ValueError("Each observation update requires entity_name, repo_id, and contents.")
            row = self._find_native_memory_entity(name=name, repo_id=repo_id)
            if not row:
                missing.append(name)
                continue
            current = [str(value) for value in _loads_json_array(row.get("observations_json", ""))]
            additions = [value for value in contents if value not in current]
            merged = current + additions
            text = "\n".join(merged)
            now = datetime.now(timezone.utc).isoformat()
            self.execute(
                f"""
MATCH (n:MemoryEntity)
WHERE n.id = "{self._escape(row.get("id", ""))}"
SET n.observation_text = "{self._escape(text)}",
    n.observations_json = "{self._escape(json.dumps(merged, sort_keys=True))}",
    n.updated_at = "{self._escape(now)}";
"""
            )
            updated.append({"name": name, "added_count": len(additions), "observations": merged})
        return {"count": len(updated), "entities": updated, "missing_names": missing, "storage_mode": "native"}

    def _search_native_memory_nodes(self, query: str, *, limit: int, repo_id: str | None) -> list[dict[str, Any]]:
        """Search explicit memory rows in native table form."""

        value = self._escape(query.strip())
        if not value:
            return []
        repo_filter = f'AND n.repo_id = "{self._escape(repo_id)}"' if repo_id else ""
        rows = self.query_csv(
            f"""
MATCH (n:MemoryEntity)
WHERE (
  n.name CONTAINS "{value}"
  OR n.entity_type CONTAINS "{value}"
  OR n.observation_text CONTAINS "{value}"
  OR n.repo_id CONTAINS "{value}"
)
{repo_filter}
RETURN n.id AS id,
       n.repo_id AS repo_id,
       n.project_id AS project_id,
       n.name AS name,
       n.entity_type AS entity_type,
       n.observation_text AS observation_text,
       n.observations_json AS observations_json,
       n.metadata_json AS metadata_json
LIMIT {self._safe_limit(limit, max_limit=1000)};
"""
        )
        return [self._native_memory_row_to_tool_row(row) for row in rows]

    def _delete_native_memory_entities(self, entity_names: list[str]) -> dict[str, Any]:
        """Delete native memory entities by name."""

        deleted: list[str] = []
        missing: list[str] = []
        for raw_name in entity_names:
            name = str(raw_name or "").strip()
            if not name:
                continue
            rows = self.query_csv(
                f"""
MATCH (n:MemoryEntity)
WHERE n.name = "{self._escape(name)}"
RETURN n.id AS id
LIMIT 100;
"""
            )
            if not rows:
                missing.append(name)
                continue
            for row in rows:
                self.execute(
                    f"""
MATCH (n:MemoryEntity)
WHERE n.id = "{self._escape(row.get("id", ""))}"
DETACH DELETE n;
"""
                )
            deleted.append(name)
        return {"count": len(deleted), "deleted_names": deleted, "missing_names": missing, "storage_mode": "native"}

    def _delete_native_memory_relations(self, relations: list[dict[str, Any]]) -> dict[str, Any]:
        """Delete native memory relation edges."""

        deleted: list[dict[str, str]] = []
        missing: list[dict[str, str]] = []
        for relation in relations:
            source = str(relation.get("from") or relation.get("source") or "").strip()
            target = str(relation.get("to") or relation.get("target") or "").strip()
            rel_type = str(relation.get("relation_type") or relation.get("type") or "RELATED_TO").strip()
            repo_id = str(relation.get("repo_id") or relation.get("project_id") or "").strip()
            if not source or not target:
                raise ValueError("Each relation delete requires from/source and to/target.")
            repo_filter = f'AND source.repo_id = "{self._escape(repo_id)}" AND target.repo_id = "{self._escape(repo_id)}"' if repo_id else ""
            existing = self.query_csv(
                f"""
MATCH (source:MemoryEntity)-[r:MemoryEntityRelation]->(target:MemoryEntity)
WHERE source.name = "{self._escape(source)}"
  AND target.name = "{self._escape(target)}"
  AND r.rel_type = "{self._escape(rel_type)}"
  {repo_filter}
RETURN r.rel_id AS rel_id
LIMIT 1;
"""
            )
            if not existing:
                missing.append({"from": source, "to": target, "relation_type": rel_type})
                continue
            self.execute(
                f"""
MATCH (source:MemoryEntity)-[r:MemoryEntityRelation]->(target:MemoryEntity)
WHERE source.name = "{self._escape(source)}"
  AND target.name = "{self._escape(target)}"
  AND r.rel_type = "{self._escape(rel_type)}"
  {repo_filter}
DELETE r;
"""
            )
            deleted.append({"from": source, "to": target, "relation_type": rel_type})
        return {"count": len(deleted), "relations": deleted, "missing": missing, "storage_mode": "native"}

    def _delete_native_memory_observations(self, observations: list[dict[str, Any]]) -> dict[str, Any]:
        """Remove selected observation strings from native memory rows."""

        updated: list[dict[str, Any]] = []
        missing: list[str] = []
        for item in observations:
            name = str(item.get("entity_name") or item.get("name") or "").strip()
            repo_id = str(item.get("repo_id") or item.get("project_id") or "").strip()
            contents = [str(value).strip() for value in item.get("contents", []) if str(value).strip()]
            if not name or not repo_id or not contents:
                raise ValueError("Each observation delete requires entity_name, repo_id, and contents.")
            row = self._find_native_memory_entity(name=name, repo_id=repo_id)
            if not row:
                missing.append(name)
                continue
            current = [str(value) for value in _loads_json_array(row.get("observations_json", ""))]
            remaining = [value for value in current if value not in contents]
            text = "\n".join(remaining)
            now = datetime.now(timezone.utc).isoformat()
            self.execute(
                f"""
MATCH (n:MemoryEntity)
WHERE n.id = "{self._escape(row.get("id", ""))}"
SET n.observation_text = "{self._escape(text)}",
    n.observations_json = "{self._escape(json.dumps(remaining, sort_keys=True))}",
    n.updated_at = "{self._escape(now)}";
"""
            )
            updated.append({"name": name, "removed_count": len(current) - len(remaining), "observations": remaining})
        return {"count": len(updated), "entities": updated, "missing_names": missing, "storage_mode": "native"}

    def _read_native_memory_graph(self, *, limit: int) -> dict[str, Any]:
        """Return native explicit-memory graph rows."""

        safe_limit = self._safe_limit(limit, max_limit=1000)
        entity_rows = self.query_csv(
            f"""
MATCH (n:MemoryEntity)
RETURN n.id AS id,
       n.repo_id AS repo_id,
       n.project_id AS project_id,
       n.name AS name,
       n.entity_type AS entity_type,
       n.observation_text AS observation_text,
       n.observations_json AS observations_json,
       n.metadata_json AS metadata_json
LIMIT {safe_limit};
"""
        )
        relation_rows = self.query_csv(
            f"""
MATCH (source:MemoryEntity)-[r:MemoryEntityRelation]->(target:MemoryEntity)
RETURN source.name AS source,
       target.name AS target,
       r.rel_type AS type,
       r.repo_id AS repo_id,
       r.project_id AS project_id
LIMIT {safe_limit};
"""
        )
        entities = [self._native_memory_row_to_tool_row(row) for row in entity_rows]
        return {
            "entities": entities,
            "relations": relation_rows,
            "entity_count": len(entities),
            "relation_count": len(relation_rows),
            "storage_mode": "native",
        }

    def _find_native_memory_entity(self, *, name: str, repo_id: str) -> dict[str, str] | None:
        """Return one native memory entity row by logical key."""

        rows = self.query_csv(
            f"""
MATCH (n:MemoryEntity)
WHERE n.repo_id = "{self._escape(repo_id)}"
  AND n.name = "{self._escape(name)}"
RETURN n.id AS id,
       n.repo_id AS repo_id,
       n.project_id AS project_id,
       n.name AS name,
       n.entity_type AS entity_type,
       n.observation_text AS observation_text,
       n.observations_json AS observations_json,
       n.metadata_json AS metadata_json
LIMIT 1;
"""
        )
        return rows[0] if rows else None

    @staticmethod
    def _native_memory_row_to_tool_row(row: dict[str, str]) -> dict[str, Any]:
        """Normalize a native ``MemoryEntity`` row to MCP memory-tool shape."""

        return {
            "name": row.get("name", ""),
            "entity_type": row.get("entity_type") or "MemoryEntity",
            "observations": _loads_json_array(row.get("observations_json", "")),
            "repo_id": row.get("repo_id", ""),
            "project_id": row.get("project_id", ""),
            "text": row.get("observation_text", ""),
            "metadata": _loads_json_object(row.get("metadata_json", "")),
            "storage_mode": "native",
        }

    def _native_code_lexical_search(
        self,
        query: str,
        *,
        limit: int,
        repo_id: str | None,
    ) -> list[dict[str, Any]]:
        """Return lexical code candidates from native Ladybug code tables.

        Native Ladybug databases do not have ``GraphNode.primary_label`` rows.
        This helper gives the existing MCP/HTTP code-search formatter the same
        candidate shape by searching the first-class ``Function``, ``Class``,
        ``File``, and ``Chunk`` tables directly.
        """

        value = self._escape(query.strip())
        if not value:
            return []
        repo_filter = lambda alias: f'AND {alias}.repo_id = "{self._escape(repo_id)}"' if repo_id else ""
        safe_limit = self._safe_limit(limit, max_limit=1000)
        rows: list[dict[str, str]] = []
        rows.extend(
            self.query_csv(
                f"""
MATCH (n:Function)
WHERE (
  n.name CONTAINS "{value}"
  OR n.qualified_name CONTAINS "{value}"
  OR n.signature CONTAINS "{value}"
  OR n.docstring CONTAINS "{value}"
  OR n.text CONTAINS "{value}"
  OR n.path CONTAINS "{value}"
)
{repo_filter("n")}
RETURN n.id AS id,
       "Function" AS primary_label,
       n.name AS name,
       n.qualified_name AS qualified_name,
       n.signature AS signature,
       n.path AS path,
       n.repo_id AS repo_id,
       n.text AS text,
       n.properties_json AS properties_json
LIMIT {safe_limit};
"""
            )
        )
        rows.extend(
            self.query_csv(
                f"""
MATCH (n:Class)
WHERE (
  n.name CONTAINS "{value}"
  OR n.qualified_name CONTAINS "{value}"
  OR n.docstring CONTAINS "{value}"
  OR n.text CONTAINS "{value}"
  OR n.path CONTAINS "{value}"
)
{repo_filter("n")}
RETURN n.id AS id,
       "Class" AS primary_label,
       n.name AS name,
       n.qualified_name AS qualified_name,
       "" AS signature,
       n.path AS path,
       n.repo_id AS repo_id,
       n.text AS text,
       n.properties_json AS properties_json
LIMIT {safe_limit};
"""
            )
        )
        rows.extend(
            self.query_csv(
                f"""
MATCH (n:File)
WHERE (
  n.name CONTAINS "{value}"
  OR n.text CONTAINS "{value}"
  OR n.path CONTAINS "{value}"
)
{repo_filter("n")}
RETURN n.id AS id,
       "File" AS primary_label,
       n.name AS name,
       n.path AS qualified_name,
       "" AS signature,
       n.path AS path,
       n.repo_id AS repo_id,
       n.text AS text,
       n.properties_json AS properties_json
LIMIT {safe_limit};
"""
            )
        )
        rows.extend(
            self.query_csv(
                f"""
MATCH (n:Chunk)
WHERE (
  n.name CONTAINS "{value}"
  OR n.text CONTAINS "{value}"
  OR n.path CONTAINS "{value}"
)
{repo_filter("n")}
RETURN n.id AS id,
       "Chunk" AS primary_label,
       n.name AS name,
       n.path AS qualified_name,
       "" AS signature,
       n.path AS path,
       n.repo_id AS repo_id,
       n.text AS text,
       n.properties_json AS properties_json
LIMIT {safe_limit};
"""
            )
        )
        candidates: list[dict[str, Any]] = []
        for rank, row in enumerate(rows[:safe_limit], start=1):
            candidates.append(self._native_code_row_to_candidate(row, rank=rank, source="lexical"))
        return candidates

    def query_csv(self, cypher: str) -> list[dict[str, str]]:
        """Run one read-only Cypher query through ``lbug`` and parse CSV rows."""

        output = self._run_lbug(cypher, read_only=True)
        return self._parse_csv_output(output)

    def execute(self, cypher: str) -> str:
        """Run one write Cypher script after explicit write opt-in."""

        self._require_writes()
        return self._run_lbug(cypher, read_only=False)

    def _single_value(self, cypher: str, column: str) -> str:
        rows = self.query_csv(cypher)
        if not rows:
            return "0"
        return rows[0].get(column, "0")

    def _table_names(self) -> set[str]:
        """Return Ladybug table names available in the current database.

        The adapter may point at either the old compatibility snapshot or the
        new native schema. Feature detection through ``CALL SHOW_TABLES`` keeps
        read paths truthful instead of assuming one layout from configuration.
        """

        if self._table_names_cache is not None:
            return self._table_names_cache
        try:
            rows = self.query_csv("CALL SHOW_TABLES() RETURN name;")
        except RuntimeError:
            self._table_names_cache = set()
        else:
            self._table_names_cache = {row.get("name", "") for row in rows if row.get("name")}
        return self._table_names_cache

    def _has_tables(self, *names: str) -> bool:
        """Return whether all named native/compatibility tables exist."""

        available = self._table_names()
        return all(name in available for name in names)

    def _native_total_count(self, tables: list[str], *, relationship: bool = False) -> str:
        """Return a summed count across native tables that exist.

        Native imports spread data across domain tables, so the old single
        ``GraphNode``/``GraphRel`` count query is no longer available. This
        summary is intentionally approximate for status output; parity scripts
        still do exact table-by-table validation.
        """

        total = 0
        for table in tables:
            if not self._has_tables(table):
                continue
            if relationship:
                cypher = f"MATCH ()-[r:{table}]->() RETURN count(r) AS count;"
            else:
                cypher = f"MATCH (n:{table}) RETURN count(n) AS count;"
            total += _int_value(self._single_value(cypher, "count"))
        return str(total)

    def _top_native_tables(
        self,
        tables: list[str],
        *,
        name_key: str,
        limit: int,
        relationship: bool = False,
    ) -> list[dict[str, str]]:
        """Return count summaries for native node or relationship tables.

        Args:
            tables: Candidate Ladybug native tables in the order Agentic Memory
                presents them operationally.
            name_key: Output key expected by legacy MCP formatters.
            limit: Maximum rows to return after sorting by count.
            relationship: Whether the tables are relationship tables.

        Returns:
            Rows shaped like the compatibility summaries, with ``count`` stored
            as a string because ``query_csv`` results are stringly typed.
        """

        rows: list[dict[str, str]] = []
        for table in tables:
            if not self._has_tables(table):
                continue
            if relationship:
                cypher = f"MATCH ()-[r:{table}]->() RETURN count(r) AS count;"
            else:
                cypher = f"MATCH (n:{table}) RETURN count(n) AS count;"
            count = self._single_value(cypher, "count")
            if _int_value(count) <= 0:
                continue
            rows.append({name_key: table, "count": count})
        rows.sort(key=lambda row: _int_value(row["count"]), reverse=True)
        return rows[: self._safe_limit(limit)]

    def _vector_query_timeout_seconds(self) -> int:
        """Return a short timeout for native vector-index subprocess calls.

        Native vector queries currently run through the ``lbug`` CLI. Hosted MCP
        requests are synchronous at the tool layer, so a slow vector subprocess
        can make health checks and other requests appear stuck. This timeout is
        intentionally shorter than the general Ladybug query timeout; lexical
        fallback still gives the caller a deterministic result when vector
        search is slow or unavailable.
        """

        default_timeout = min(self.timeout_seconds, 5)
        return _env_int("AM_LADYBUG_VECTOR_QUERY_TIMEOUT_SECONDS", default_timeout)

    def _run_lbug(
        self,
        cypher: str,
        *,
        read_only: bool = True,
        timeout_seconds: int | None = None,
    ) -> str:
        # Ladybug's VECTOR extension is loaded per CLI session. Native
        # Agentic Memory databases have vector indexes on embedding-bearing
        # tables, and Ladybug refuses inserts into those indexed tables unless
        # the extension is loaded in the current write process. Read vector
        # queries that need the extension load it explicitly so their CSV
        # parsers can skip extension-result noise by known headers.
        vector_prefix = "" if read_only else "LOAD VECTOR;\n"
        script = vector_prefix + cypher.strip() + "\n:quit\n"
        history_dir = Path.home() / ".lbdb"
        history_dir.mkdir(parents=True, exist_ok=True)
        (history_dir / "history.txt").touch(exist_ok=True)
        cmd = [str(self.paths.cli), str(self.paths.database), "-m", "csv", "-s", "-b"]
        if read_only:
            cmd.insert(2, "-r")
        effective_timeout = self.timeout_seconds if timeout_seconds is None else timeout_seconds
        try:
            proc = subprocess.run(
                cmd,
                input=script,
                text=True,
                encoding="utf-8",
                errors="replace",
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                timeout=effective_timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError(
                "Ladybug CLI timed out after "
                f"{effective_timeout}s while running:\n{_query_preview(cypher)}"
            ) from exc
        if proc.returncode != 0:
            raise RuntimeError(
                "Ladybug CLI failed with exit code "
                f"{proc.returncode} while running:\n{_query_preview(cypher)}\n\n"
                f"Output:\n{proc.stdout}"
            )
        if any(line.lstrip().startswith("Error:") for line in proc.stdout.splitlines()):
            raise RuntimeError(
                "Ladybug CLI reported an error while running:\n"
                f"{_query_preview(cypher)}\n\nOutput:\n{proc.stdout}"
            )
        return proc.stdout

    def _hit_from_row(self, row: dict[str, str]) -> GraphNodeHit:
        return GraphNodeHit(
            node_id=row.get("node_id", ""),
            primary_label=row.get("primary_label", ""),
            labels=row.get("labels", ""),
            name=row.get("name", ""),
            path=row.get("path", ""),
            qualified_name=row.get("qualified_name", ""),
            repo_id=row.get("repo_id", ""),
            project_id=row.get("project_id", ""),
            text=row.get("text", ""),
            properties_json=row.get("properties_json", ""),
        )

    def _native_row_to_hit(self, row: dict[str, str]) -> GraphNodeHit:
        """Normalize one native-table row into the compatibility hit object."""

        return self._hit_from_row(row)

    def _find_memory_entity(self, *, name: str, repo_id: str) -> GraphNodeHit | None:
        rows = self.query_csv(
            f"""
MATCH (n:GraphNode)
WHERE n.primary_label = "MemoryEntity"
  AND n.repo_id = "{self._escape(repo_id)}"
  AND n.name = "{self._escape(name)}"
RETURN n.node_id AS node_id,
       n.primary_label AS primary_label,
       n.labels AS labels,
       n.name AS name,
       n.path AS path,
       n.qualified_name AS qualified_name,
       n.repo_id AS repo_id,
       n.project_id AS project_id,
       n.text AS text,
       n.properties_json AS properties_json
LIMIT 1;
"""
        )
        return self._hit_from_row(rows[0]) if rows else None

    def _query_embedding(self, query: str) -> list[float]:
        """Generate a code query embedding for the local Ladybug vector scan.

        The method is intentionally isolated so tests can monkeypatch it and so
        missing provider credentials degrade to lexical retrieval without
        hiding that dense search was skipped in provenance.
        """

        try:
            service = build_embedding_service("code")
            return [float(value) for value in service.embed(query)]
        except Exception:
            return []

    def _vector_candidate_search(
        self,
        query_vector: list[float],
        *,
        limit: int,
        repo_id: str | None,
    ) -> list[dict[str, Any]]:
        """Return dense code candidates from Ladybug chunk embeddings.

        Neo4j vector search ranks ``Chunk`` nodes and then follows
        ``(:Chunk)-[:DESCRIBES]->(target)`` to return the code entity. The
        native Ladybug schema stores fresh vectors in ``Chunk.embedding`` and
        can query them through the vector extension. Compatibility snapshots are
        still supported by parsing ``GraphNode.properties_json.embedding``.
        """

        if self._has_tables("Chunk", "DESCRIBES"):
            indexed_rows = self._native_vector_index_candidate_search(
                query_vector,
                limit=limit,
                repo_id=repo_id,
            )
            if indexed_rows:
                return indexed_rows
            return self._native_vector_scan_candidate_search(
                query_vector,
                limit=limit,
                repo_id=repo_id,
            )

        repo_clause = self._repo_clause("chunk", repo_id)
        rows = self.query_csv(
            f"""
MATCH (chunk:GraphNode)
WHERE chunk.primary_label = "Chunk"
  {repo_clause}
  AND chunk.properties_json CONTAINS "embedding"
RETURN chunk.node_id AS node_id,
       chunk.primary_label AS primary_label,
       chunk.labels AS labels,
       chunk.name AS name,
       chunk.path AS path,
       chunk.qualified_name AS qualified_name,
       chunk.repo_id AS repo_id,
       chunk.project_id AS project_id,
       chunk.text AS text,
       chunk.properties_json AS properties_json
LIMIT {self._safe_limit(max(limit * 4, limit), max_limit=10000)};
"""
        )
        scored: list[tuple[float, GraphNodeHit]] = []
        for row in rows:
            hit = self._hit_from_row(row)
            embedding = _embedding_from_properties(hit.properties)
            if not _is_valid_vector(embedding) or len(embedding) != len(query_vector):
                continue
            score = _cosine_similarity(query_vector, embedding)
            if score <= 0:
                continue
            scored.append((score, hit))

        dense_rows: list[dict[str, Any]] = []
        for rank, (score, chunk) in enumerate(
            sorted(scored, key=lambda item: (-item[0], item[1].path, item[1].node_id))[:limit],
            start=1,
        ):
            target = self._described_target_for_chunk(chunk, repo_id=repo_id)
            props = target.properties if target else chunk.properties
            labels = (
                [part for part in (target.labels if target else chunk.labels).split("|") if part]
                or [target.primary_label if target else chunk.primary_label]
            )
            dense_rows.append(
                {
                    "name": (target.name if target else chunk.name)
                    or (target.qualified_name if target else chunk.qualified_name)
                    or chunk.path
                    or "Unknown",
                    "sig": props.get("signature")
                    or (target.qualified_name if target else chunk.qualified_name)
                    or (target.path if target else chunk.path)
                    or (target.name if target else chunk.name),
                    "score": score,
                    "text": chunk.text or (target.text if target else ""),
                    "path": (target.path if target else chunk.path),
                    "repo_id": (target.repo_id if target else chunk.repo_id),
                    "labels": labels,
                    "_dense_rank": rank,
                    "_dense_score": score,
                    "_candidate_sources": ["dense"],
                }
        )
        return dense_rows

    def _native_vector_index_candidate_search(
        self,
        query_vector: list[float],
        *,
        limit: int,
        repo_id: str | None,
    ) -> list[dict[str, Any]]:
        """Query Ladybug's native HNSW vector index for embedded code chunks.

        ``LOAD VECTOR`` is included in the same CLI session because every
        ``lbug`` invocation is a new process. If the extension or index is not
        available, callers fall back to the native table scan path.
        """

        vector_literal = _vector_literal(query_vector)
        safe_limit = self._safe_limit(limit, max_limit=1000)
        try:
            output = self._run_lbug(
                f"""
LOAD VECTOR;
CALL QUERY_VECTOR_INDEX(
  "Chunk",
  "code_chunk_embedding_index",
  {vector_literal},
  {safe_limit},
  efs := 200
)
WITH node AS chunk, distance
RETURN chunk.id AS id,
       chunk.repo_id AS repo_id,
       chunk.path AS path,
       chunk.name AS name,
       chunk.text AS text,
       chunk.properties_json AS properties_json,
       distance AS distance;
""",
                read_only=True,
            )
        except RuntimeError:
            return []
        rows = self._parse_csv_output_from_header(
            output,
            "id,repo_id,path,name,text,properties_json,distance",
        )

        candidates: list[dict[str, Any]] = []
        for rank, row in enumerate(rows, start=1):
            if repo_id and row.get("repo_id") != repo_id:
                continue
            score = max(0.0, 1.0 - _float_value(row.get("distance")))
            candidates.extend(
                self._native_chunk_to_code_candidates(
                    row,
                    rank=rank,
                    score=score,
                    vector_backend="native_index",
                    repo_id=repo_id,
                )
            )
        return candidates[:safe_limit]

    def _native_vector_scan_candidate_search(
        self,
        query_vector: list[float],
        *,
        limit: int,
        repo_id: str | None,
    ) -> list[dict[str, Any]]:
        """Fallback dense search over native ``Chunk.embedding`` values.

        This is slower than ``QUERY_VECTOR_INDEX`` but still uses the new native
        vector fields. It keeps local parity functional while vector indexes are
        being created, repaired, or unavailable in older Ladybug builds.
        """

        repo_filter = f'AND chunk.repo_id = "{self._escape(repo_id)}"' if repo_id else ""
        rows = self.query_csv(
            f"""
MATCH (chunk:Chunk)
WHERE chunk.embedding IS NOT NULL
  {repo_filter}
RETURN chunk.id AS id,
       chunk.repo_id AS repo_id,
       chunk.path AS path,
       chunk.name AS name,
       chunk.text AS text,
       chunk.embedding AS embedding,
       chunk.properties_json AS properties_json
LIMIT {self._safe_limit(max(limit * 8, limit), max_limit=10000)};
"""
        )
        scored: list[tuple[float, dict[str, str]]] = []
        for row in rows:
            embedding = _parse_vector_value(row.get("embedding", ""))
            if not _is_valid_vector(embedding) or len(embedding) != len(query_vector):
                continue
            score = _cosine_similarity(query_vector, embedding)
            if score > 0:
                scored.append((score, row))

        candidates: list[dict[str, Any]] = []
        for rank, (score, row) in enumerate(
            sorted(scored, key=lambda item: (-item[0], item[1].get("path", ""), item[1].get("id", "")))[:limit],
            start=1,
        ):
            candidates.extend(
                self._native_chunk_to_code_candidates(
                    row,
                    rank=rank,
                    score=score,
                    vector_backend="native_scan",
                    repo_id=repo_id,
                )
            )
        return candidates[:limit]

    def _native_chunk_to_code_candidates(
        self,
        row: dict[str, str],
        *,
        rank: int,
        score: float,
        vector_backend: str,
        repo_id: str | None,
    ) -> list[dict[str, Any]]:
        """Hydrate one native chunk vector hit through ``DESCRIBES`` edges."""

        chunk_id = row.get("id", "")
        target_rows = self.query_csv(
            f"""
MATCH (chunk:Chunk)-[:DESCRIBES]->(target:Function)
WHERE chunk.id = "{self._escape(chunk_id)}"
RETURN target.id AS id,
       "Function" AS primary_label,
       target.name AS name,
       target.qualified_name AS qualified_name,
       target.signature AS signature,
       target.path AS path,
       target.repo_id AS repo_id,
       target.text AS text,
       target.properties_json AS properties_json
LIMIT 10;
"""
        )
        target_rows.extend(
            self.query_csv(
                f"""
MATCH (chunk:Chunk)-[:DESCRIBES]->(target:Class)
WHERE chunk.id = "{self._escape(chunk_id)}"
RETURN target.id AS id,
       "Class" AS primary_label,
       target.name AS name,
       target.qualified_name AS qualified_name,
       "" AS signature,
       target.path AS path,
       target.repo_id AS repo_id,
       target.text AS text,
       target.properties_json AS properties_json
LIMIT 10;
"""
            )
        )
        if not target_rows:
            target_rows = [
                {
                    "id": chunk_id,
                    "primary_label": "Chunk",
                    "name": row.get("name", ""),
                    "qualified_name": row.get("path", ""),
                    "signature": "",
                    "path": row.get("path", ""),
                    "repo_id": row.get("repo_id", ""),
                    "text": row.get("text", ""),
                    "properties_json": row.get("properties_json", ""),
                }
            ]

        candidates: list[dict[str, Any]] = []
        for target in target_rows:
            if repo_id and target.get("repo_id") != repo_id:
                continue
            candidate = self._native_code_row_to_candidate(target, rank=rank, source="dense")
            candidate["text"] = row.get("text") or candidate.get("text", "")
            candidate["_dense_score"] = score
            candidate["_vector_backend"] = vector_backend
            candidates.append(candidate)
        return candidates

    @staticmethod
    def _native_code_row_to_candidate(row: dict[str, str], *, rank: int, source: str) -> dict[str, Any]:
        """Normalize one native code row to the Neo4j code-search row shape."""

        primary_label = row.get("primary_label") or "Chunk"
        signature = row.get("signature") or row.get("qualified_name") or row.get("path") or row.get("name")
        candidate: dict[str, Any] = {
            "name": row.get("name") or row.get("qualified_name") or row.get("path") or "Unknown",
            "sig": signature,
            "score": 1.0 / float(rank),
            "text": row.get("text", ""),
            "path": row.get("path", ""),
            "repo_id": row.get("repo_id", ""),
            "labels": [primary_label],
            "_candidate_sources": [source],
        }
        if source == "dense":
            candidate["_dense_rank"] = rank
            candidate["_dense_score"] = 1.0 / float(rank)
        else:
            candidate["_lexical_rank"] = rank
            candidate["_lexical_score"] = 1.0 / float(rank)
        return candidate

    @staticmethod
    def _compat_code_hit_to_candidate(hit: GraphNodeHit, *, rank: int) -> dict[str, Any]:
        """Normalize one compatibility ``GraphNode`` hit to a code candidate."""

        props = hit.properties
        labels = [part for part in hit.labels.split("|") if part] or [hit.primary_label]
        return {
            "name": hit.name or hit.qualified_name or hit.path or "Unknown",
            "sig": props.get("signature") or hit.qualified_name or hit.path or hit.name,
            "score": 1.0 / float(rank),
            "text": hit.text,
            "path": hit.path,
            "repo_id": hit.repo_id,
            "labels": labels,
            "_lexical_rank": rank,
            "_lexical_score": 1.0 / float(rank),
            "_candidate_sources": ["lexical"],
            "retrieval_provenance": {
                "backend": "ladybug",
                "policy": "safe",
                "mode": "ladybug_lexical",
                "retrieval_mode": "ladybug_lexical",
                "candidate_sources": ["lexical"],
                "rank": rank,
                "vector_search_applied": False,
                "graph_reranking_applied": False,
                "graph_edge_types_used": [],
                "notes": ["Ladybug graph adapter is using lexical retrieval."],
            },
        }

    def _described_target_for_chunk(
        self,
        chunk: GraphNodeHit,
        *,
        repo_id: str | None,
    ) -> GraphNodeHit | None:
        """Return the code entity described by one embedded chunk, if present."""

        repo_clause = self._repo_clause("target", repo_id)
        rows = self.query_csv(
            f"""
MATCH (chunk:GraphNode)-[r:GraphRel]->(target:GraphNode)
WHERE chunk.node_id = "{self._escape(chunk.node_id)}"
  AND r.rel_type = "DESCRIBES"
  {repo_clause}
RETURN target.node_id AS node_id,
       target.primary_label AS primary_label,
       target.labels AS labels,
       target.name AS name,
       target.path AS path,
       target.qualified_name AS qualified_name,
       target.repo_id AS repo_id,
       target.project_id AS project_id,
       target.text AS text,
       target.properties_json AS properties_json
LIMIT 1;
"""
        )
        return self._hit_from_row(rows[0]) if rows else None

    def _merge_code_candidate_rows(
        self,
        *,
        dense_rows: list[dict[str, Any]],
        lexical_rows: list[dict[str, Any]],
        limit: int,
        vector_attempted: bool,
    ) -> list[dict[str, Any]]:
        """Merge Ladybug dense and lexical code candidates with Neo4j-style RRF."""

        rrf_constant = 60.0
        merged: dict[str, dict[str, Any]] = {}

        def row_key(row: dict[str, Any]) -> str:
            return str(row.get("sig") or row.get("path") or row.get("name") or "").strip()

        def rrf(rank: int | None) -> float:
            return 0.0 if rank is None else 1.0 / (rrf_constant + float(rank))

        for row in dense_rows + lexical_rows:
            key = row_key(row)
            if not key:
                continue
            existing = merged.get(key)
            if existing is None:
                merged[key] = dict(row)
                continue
            sources = list(existing.get("_candidate_sources") or [])
            for source in row.get("_candidate_sources") or []:
                if source not in sources:
                    sources.append(source)
            existing["_candidate_sources"] = sources
            for field in ("_dense_rank", "_dense_score", "_lexical_rank", "_lexical_score"):
                if row.get(field) is not None:
                    existing[field] = row[field]
            if len(str(existing.get("text") or "")) < len(str(row.get("text") or "")):
                existing["text"] = row.get("text")

        ranked: list[dict[str, Any]] = []
        for row in merged.values():
            dense_rank = row.get("_dense_rank")
            lexical_rank = row.get("_lexical_rank")
            row["_dense_rrf"] = rrf(int(dense_rank)) if dense_rank is not None else 0.0
            row["_lexical_rrf"] = rrf(int(lexical_rank)) if lexical_rank is not None else 0.0
            row["score"] = row["_dense_rrf"] + row["_lexical_rrf"]
            sources = list(row.get("_candidate_sources") or [])
            vector_applied = "dense" in sources
            mode = "ladybug_hybrid" if vector_applied and "lexical" in sources else (
                "ladybug_vector" if vector_applied else "ladybug_lexical"
            )
            row["retrieval_provenance"] = {
                "backend": "ladybug",
                "policy": "safe",
                "mode": mode,
                "retrieval_mode": mode,
                "candidate_sources": sources,
                "rank": None,
                "vector_search_applied": vector_applied,
                "vector_search_attempted": vector_attempted,
                "graph_reranking_applied": False,
                "graph_edge_types_used": [],
                "notes": [
                    _ladybug_vector_note(str(row.get("_vector_backend") or "compat_scan"))
                    if vector_applied
                    else "Ladybug vector search skipped or returned no dense candidates; lexical retrieval used."
                ],
            }
            ranked.append(row)

        ranked.sort(
            key=lambda row: (
                -float(row.get("score", 0.0) or 0.0),
                -float(row.get("_dense_score", 0.0) or 0.0),
                -float(row.get("_lexical_score", 0.0) or 0.0),
                row_key(row),
            )
        )
        for rank, row in enumerate(ranked, start=1):
            row["retrieval_provenance"]["rank"] = rank
        return ranked[:limit]

    def _git_author_for_sha(self, sha: str) -> dict[str, Any]:
        if not sha:
            return {}
        rows = self.query_csv(
            f"""
MATCH (commit:GraphNode)-[r:GraphRel]->(author:GraphNode)
WHERE commit.primary_label = "GitCommit"
  AND commit.properties_json CONTAINS "{self._escape(sha)}"
  AND r.rel_type = "AUTHORED_BY"
RETURN author.properties_json AS author_props
LIMIT 1;
"""
        )
        if not rows:
            return {}
        return _loads_json_object(rows[0].get("author_props", ""))

    def _repo_clause(self, alias: str, repo_id: str | None) -> str:
        if not repo_id:
            return ""
        return f'AND {alias}.repo_id = "{self._escape(repo_id)}"'

    def _require_writes(self) -> None:
        if not self.allow_writes:
            raise PermissionError(
                "Ladybug writes are disabled. Set AM_LADYBUG_ALLOW_WRITES=1 "
                "or construct LadybugGraphStore(allow_writes=True)."
            )

    @staticmethod
    def _parse_csv_output(output: str) -> list[dict[str, str]]:
        clean = ANSI_RE.sub("", output)
        candidate_lines = []
        for raw_line in clean.splitlines():
            line = raw_line.strip("\ufeff")
            if not line:
                continue
            if line.startswith(PROGRESS_PREFIXES):
                continue
            if line.startswith("Opening the database"):
                continue
            if line.startswith("Enter "):
                continue
            candidate_lines.append(line)

        if not candidate_lines:
            return []

        # The first non-progress line should be the CSV header for one-query
        # executions. If Ladybug prints any other notice, skip until a line that
        # looks like a comma-separated header.
        start = 0
        for index, line in enumerate(candidate_lines):
            if "," in line or re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", line):
                start = index
                break
        csv_text = "\n".join(candidate_lines[start:])
        reader = csv.DictReader(StringIO(csv_text))
        return [dict(row) for row in reader]

    @staticmethod
    def _parse_csv_output_from_header(output: str, header: str) -> list[dict[str, str]]:
        """Parse the final CSV result set that starts with a known header.

        Some Ladybug extension calls emit a small ``result`` table before the
        real query rows, for example ``LOAD VECTOR;`` followed by
        ``QUERY_VECTOR_INDEX``. The generic parser intentionally assumes one
        result set, so vector queries use this helper to skip extension notices
        and parse the intended table.
        """

        clean = ANSI_RE.sub("", output)
        candidate_lines: list[str] = []
        for raw_line in clean.splitlines():
            line = raw_line.strip("\ufeff")
            if not line or line.startswith(PROGRESS_PREFIXES):
                continue
            if line.startswith("Opening the database") or line.startswith("Enter "):
                continue
            candidate_lines.append(line)
        start = -1
        for index, line in enumerate(candidate_lines):
            if line == header:
                start = index
        if start < 0:
            return []
        reader = csv.DictReader(StringIO("\n".join(candidate_lines[start:])))
        return [dict(row) for row in reader]

    @staticmethod
    def _resolve_paths(
        *,
        database: str | Path | None,
        cli: str | Path | None,
    ) -> LadybugPaths:
        db = Path(
            database
            or os.getenv("AM_LADYBUG_DB_PATH", "").strip()
            or DEFAULT_LADYBUG_DB
        )
        lbug = Path(
            cli
            or os.getenv("AM_LADYBUG_CLI_PATH", "").strip()
            or DEFAULT_LADYBUG_CLI
        )
        if not db.exists():
            raise FileNotFoundError(f"Ladybug database not found: {db}")
        if not lbug.exists():
            raise FileNotFoundError(f"Ladybug CLI not found: {lbug}")
        return LadybugPaths(database=db, cli=lbug)

    @staticmethod
    def _safe_limit(limit: int, *, max_limit: int = 50) -> int:
        return max(1, min(int(limit), max_limit))

    @staticmethod
    def _escape(value: str) -> str:
        return value.replace("\\", "\\\\").replace('"', '\\"').replace("\r", " ").replace("\n", " ")

    def _contains_clause(self, query: str) -> str:
        value = self._escape(query)
        fields = ("text", "content", "name", "path", "qualified_name", "repo_id", "project_id")
        return "(" + " OR ".join(f'n.{field} CONTAINS "{value}"' for field in fields) + ")"

    @staticmethod
    def _normalize_path(file_path: str) -> str:
        return file_path.strip().replace("\\", "/")


def format_hits(hits: Iterable[GraphNodeHit], *, heading: str) -> str:
    """Format search hits for MCP text output."""

    rows = list(hits)
    if not rows:
        return f"{heading}\n\nNo Ladybug GraphNode results found."
    lines = [heading]
    for index, hit in enumerate(rows, start=1):
        title = hit.name or hit.qualified_name or hit.path or hit.node_id
        lines.append(f"\n{index}. **{title}** [{hit.primary_label or 'unknown'}]")
        lines.append(f"   Node ID: `{hit.node_id}`")
        if hit.repo_id:
            lines.append(f"   Repo ID: `{hit.repo_id}`")
        if hit.project_id:
            lines.append(f"   Project ID: `{hit.project_id}`")
        if hit.path and hit.path != title:
            lines.append(f"   Path: `{hit.path}`")
        excerpt = clip(hit.text, 600)
        if excerpt:
            lines.append(f"   ```\n{excerpt}\n   ```")
    return "\n".join(lines)


def format_neighbors(neighbors: Iterable[GraphNeighbor], *, node_id: str) -> str:
    """Format one-hop expansion rows for MCP text output."""

    rows = list(neighbors)
    if not rows:
        return f"No Ladybug GraphRel neighbors found for `{node_id}`."
    lines = [f"Found {len(rows)} Ladybug neighbor(s) for `{node_id}`:"]
    for index, neighbor in enumerate(rows, start=1):
        title = neighbor.name or neighbor.path or neighbor.node_id
        lines.append(
            f"\n{index}. `{neighbor.direction}` -[{neighbor.rel_type}]-> "
            f"**{title}** [{neighbor.primary_label or 'unknown'}]"
        )
        lines.append(f"   Node ID: `{neighbor.node_id}`")
        if neighbor.path and neighbor.path != title:
            lines.append(f"   Path: `{neighbor.path}`")
        excerpt = clip(neighbor.text, 300)
        if excerpt:
            lines.append(f"   ```\n{excerpt}\n   ```")
    return "\n".join(lines)


def clip(value: str, max_chars: int) -> str:
    """Clip long values for MCP display."""

    text = (value or "").strip()
    if len(text) <= max_chars:
        return text
    return text[: max_chars - 3].rstrip() + "..."


def _loads_json_object(value: str) -> dict[str, Any]:
    """Best-effort JSON object decoder for migrated Neo4j property blobs."""

    if not value:
        return {}
    try:
        decoded = json.loads(value)
    except json.JSONDecodeError:
        return {}
    return decoded if isinstance(decoded, dict) else {}


def _loads_json_array(value: str) -> list[Any]:
    """Best-effort JSON array decoder for native Ladybug list fields."""

    if not value:
        return []
    try:
        decoded = json.loads(value)
    except json.JSONDecodeError:
        return []
    return decoded if isinstance(decoded, list) else []


def _module_for_primary_label(primary_label: str) -> str:
    """Map a compatibility label to the unified-search module namespace."""

    if primary_label in {"Function", "Class", "File", "Chunk"}:
        return "code"
    if primary_label in {"Turn", "Conversation", "ConversationTurn", "ConversationSession"}:
        return "conversation"
    if primary_label in {"Report", "Finding", "ResearchReport", "ResearchChunk", "ResearchFinding"}:
        return "web"
    if primary_label in {"GitCommit", "GitFileVersion", "GitIssue", "GitPullRequest"}:
        return "git"
    return "memory"


def _source_kind_for_primary_label(primary_label: str) -> str:
    """Return a stable source-kind string for a compatibility label."""

    mapping = {
        "Function": "code_entity",
        "Class": "code_entity",
        "File": "code_file",
        "Chunk": "chunk",
        "Turn": "conversation_turn",
        "Conversation": "conversation",
        "ConversationTurn": "conversation_turn",
        "ConversationSession": "conversation",
        "Report": "research_report",
        "Finding": "research_finding",
        "ResearchReport": "research_report",
        "ResearchChunk": "research_chunk",
        "ResearchFinding": "research_finding",
        "GitCommit": "git_commit",
        "GitFileVersion": "git_file_version",
        "GitIssue": "git_issue",
        "GitPullRequest": "git_pull_request",
        "MemoryEntity": "memory_entity",
    }
    return mapping.get(primary_label, "memory")


def _embedding_from_properties(properties: dict[str, Any]) -> list[float]:
    """Extract one numeric embedding vector from migrated property JSON."""

    raw = properties.get("embedding")
    if not isinstance(raw, list):
        return []
    vector: list[float] = []
    for value in raw:
        if not isinstance(value, (int, float)) or not math.isfinite(float(value)):
            return []
        vector.append(float(value))
    return vector


def _parse_vector_value(value: str) -> list[float]:
    """Parse a Ladybug CSV vector cell into a Python float list.

    Ladybug prints fixed-size arrays in a bracketed textual form. Keeping this
    parser narrow avoids using ``eval`` on database output while still allowing
    the native scan fallback to compare vectors when HNSW indexes are absent.
    """

    text = (value or "").strip()
    if not text:
        return []
    if text.startswith("[") and text.endswith("]"):
        text = text[1:-1]
    vector: list[float] = []
    for part in text.split(","):
        item = part.strip()
        if not item:
            continue
        try:
            number = float(item)
        except ValueError:
            return []
        if not math.isfinite(number):
            return []
        vector.append(number)
    return vector


def _table_name_from_create_statement(statement: str) -> str | None:
    """Extract the table name from a native Ladybug ``CREATE * TABLE`` DDL."""

    match = re.search(r"CREATE\s+(?:NODE|REL)\s+TABLE\s+([A-Za-z_][A-Za-z0-9_]*)", statement, re.IGNORECASE)
    return match.group(1) if match else None


def _filter_ladybug_rows_as_of(rows: list[dict[str, Any]], as_of: str | None) -> list[dict[str, Any]]:
    """Apply a simple ISO timestamp ceiling to native Ladybug result rows."""

    if not as_of:
        return rows
    filtered: list[dict[str, Any]] = []
    for row in rows:
        timestamp = row.get("ingested_at") or row.get("timestamp")
        if not timestamp or str(timestamp) <= as_of:
            filtered.append(row)
    return filtered


def _vector_literal(vector: list[float]) -> str:
    """Serialize a finite vector for Ladybug vector-extension Cypher calls."""

    values: list[str] = []
    for value in vector:
        number = float(value)
        if not math.isfinite(number):
            raise ValueError("Vector literals cannot contain non-finite values.")
        values.append(repr(number))
    return "[" + ", ".join(values) + "]"


def _is_valid_vector(vector: list[float]) -> bool:
    """Return whether a vector is finite and non-zero."""

    if not vector:
        return False
    norm_sq = sum(value * value for value in vector if math.isfinite(value))
    return math.isfinite(norm_sq) and norm_sq > 0.0 and len(vector) > 0


def _cosine_similarity(left: list[float], right: list[float]) -> float:
    """Compute cosine similarity for two already-validated same-length vectors."""

    if len(left) != len(right) or not left:
        return 0.0
    dot = sum(a * b for a, b in zip(left, right, strict=True))
    left_norm = math.sqrt(sum(a * a for a in left))
    right_norm = math.sqrt(sum(b * b for b in right))
    if left_norm <= 0.0 or right_norm <= 0.0:
        return 0.0
    return dot / (left_norm * right_norm)


def _ladybug_vector_note(vector_backend: str) -> str:
    """Return a provenance note for the Ladybug vector execution path."""

    if vector_backend == "native_index":
        return "Ladybug vector parity used QUERY_VECTOR_INDEX over native Chunk.embedding."
    if vector_backend == "native_scan":
        return "Ladybug vector parity used native Chunk.embedding with a bounded local cosine scan because no index result was available."
    return "Ladybug vector parity used compatibility GraphNode.properties_json embeddings with a bounded local cosine scan."


def _float_value(value: Any) -> float:
    """Parse a float-ish database value without throwing into search callers."""

    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _turn_hit_to_row(hit: GraphNodeHit) -> dict[str, Any]:
    """Normalize a Ladybug Turn node to the conversation route row shape."""

    props = hit.properties
    content = str(props.get("content") or hit.text or "")
    return {
        "session_id": str(props.get("session_id") or ""),
        "turn_index": _int_value(props.get("turn_index")),
        "role": str(props.get("role") or ""),
        "content": content,
        "project_id": str(props.get("project_id") or hit.project_id or ""),
        "workspace_id": str(props.get("workspace_id") or ""),
        "device_id": str(props.get("device_id") or ""),
        "agent_id": str(props.get("agent_id") or ""),
        "source_agent": str(props.get("source_agent") or ""),
        "timestamp": props.get("timestamp"),
        "ingested_at": props.get("ingested_at"),
        "entities": props.get("entities") or [],
        "entity_types": props.get("entity_types") or [],
        "node_id": hit.node_id,
    }


def _env_int(name: str, default: int) -> int:
    """Parse a positive integer environment override with a safe default."""

    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        return max(1, int(raw))
    except ValueError:
        return default


def _query_preview(cypher: str, *, max_chars: int = 1200) -> str:
    """Return a bounded Cypher preview for Ladybug subprocess failures.

    Ladybug CLI/storage errors can come back without enough context to know
    whether table discovery, vector index setup, a node write, or a relationship
    write failed. Including a short query preview in exceptions keeps operator
    debugging concrete without dumping huge embedded vectors into the terminal.
    """

    compact = re.sub(r"\s+", " ", cypher.strip())
    if len(compact) <= max_chars:
        return compact
    return compact[: max_chars - 3] + "..."


def _truthy(value: str | None) -> bool:
    """Return whether an environment-style value should enable a feature."""

    return (value or "").strip().lower() in {"1", "true", "yes", "on"}


def _int_value(value: Any) -> int:
    """Parse numeric Ladybug/JSON values without throwing from format noise."""

    try:
        return int(value)
    except (TypeError, ValueError):
        return 0
