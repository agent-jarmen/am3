"""Backfill public temporal retrieval rows from existing Neo4j memory edges.

This script repairs the hosted/public temporal contract when SpacetimeDB has
been started or republished after Neo4j already contains research and
conversation memory. The normal ingestion pipelines shadow-write new
``MENTIONS`` / ``ABOUT`` relationships into SpacetimeDB, but historical Neo4j
rows need an explicit replay so public MCP search can retrieve temporal-backed
results instead of failing closed with ``empty_temporal_result``.

The backfill is intentionally narrow:

- only ``:Memory`` research and conversation turn nodes are replayed;
- only entity relationships used as temporal retrieval seeds are replayed;
- code graph relationships are ignored because code retrieval is not part of
  the hosted/public temporal-first contract.
"""

from __future__ import annotations

import argparse
import logging
import os
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from neo4j import GraphDatabase

from agentic_memory.temporal.bridge import TemporalBridge

logger = logging.getLogger("backfill_public_temporal_from_neo4j")


@dataclass(frozen=True)
class TemporalRelationBackfillRow:
    """One Neo4j memory-entity edge converted to a temporal bridge write."""

    project_id: str
    subject_kind: str
    subject_name: str
    predicate: str
    object_kind: str
    object_name: str
    source_kind: str
    source_id: str
    raw_excerpt: str
    valid_from_us: int
    confidence: float


def _iso_to_micros(value: str | None) -> int:
    """Convert an ISO timestamp into UTC microseconds.

    Args:
        value: ISO-8601 timestamp from Neo4j. Missing or malformed values fall
            back to the current time because SpacetimeDB requires a concrete
            validity timestamp.

    Returns:
        UTC Unix microseconds.
    """
    if not value:
        return int(datetime.now(timezone.utc).timestamp() * 1_000_000)
    try:
        normalized = value.replace("Z", "+00:00")
        dt = datetime.fromisoformat(normalized)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return int(dt.timestamp() * 1_000_000)
    except ValueError:
        logger.warning("Invalid temporal timestamp %r; using current time.", value)
        return int(datetime.now(timezone.utc).timestamp() * 1_000_000)


def _memory_subject_kind(labels: list[str], source_type: str | None) -> str:
    """Map Neo4j labels/source metadata to the SpacetimeDB subject kind."""
    if "Turn" in labels or source_type == "conversation":
        return "conversation_turn"
    if "Finding" in labels:
        return "research_finding"
    if "Chunk" in labels:
        return "research_chunk"
    if "Report" in labels:
        return "research_report"
    return "memory"


def _memory_subject_name(
    *,
    labels: list[str],
    source_key: str | None,
    content_hash: str | None,
    session_id: str | None,
    turn_index: int | None,
) -> str:
    """Build the same stable subject ids used by the live ingestion pipelines."""
    if "Turn" in labels and session_id is not None and turn_index is not None:
        return f"{session_id}:{turn_index}"
    if source_key and content_hash:
        return f"{source_key}:{content_hash}"
    if session_id and content_hash:
        return f"{session_id}:{content_hash}"
    return content_hash or session_id or "unknown-memory"


def _rows_from_neo4j(
    *,
    neo4j_uri: str,
    neo4j_user: str,
    neo4j_password: str,
    project_id: str | None,
    limit: int | None,
) -> Iterable[TemporalRelationBackfillRow]:
    """Yield temporal replay rows from Neo4j.

    Args:
        neo4j_uri: Bolt URI for the hosted/public Neo4j graph.
        neo4j_user: Neo4j username.
        neo4j_password: Neo4j password.
        project_id: Optional project scope to replay.
        limit: Optional maximum number of rows for smoke tests.

    Yields:
        Rows ready for ``TemporalBridge.ingest_relation``.
    """
    query = """
    MATCH (m:Memory)-[r]->(e:Entity)
    WHERE type(r) IN ["MENTIONS", "ABOUT"]
      AND (m:Research OR m:Turn OR m:Conversation)
      AND m.project_id IS NOT NULL
      AND ($project_id IS NULL OR m.project_id = $project_id)
    RETURN
      labels(m) AS labels,
      m.project_id AS project_id,
      m.source_type AS source_type,
      m.source_key AS source_key,
      m.content_hash AS content_hash,
      m.session_id AS session_id,
      m.turn_index AS turn_index,
      coalesce(m.text, m.content, m.title, "") AS raw_excerpt,
      type(r) AS predicate,
      r.valid_from AS valid_from,
      coalesce(r.confidence, 1.0) AS confidence,
      e.name AS object_name,
      coalesce(e.type, head([label IN labels(e) WHERE label <> "Entity"]), "unknown") AS object_kind
    ORDER BY m.project_id, m.session_id, m.turn_index, m.content_hash, object_name
    """
    if limit is not None:
        query += "\nLIMIT $limit"

    with GraphDatabase.driver(neo4j_uri, auth=(neo4j_user, neo4j_password)) as driver:
        with driver.session() as session:
            for row in session.run(query, project_id=project_id, limit=limit):
                labels = list(row["labels"] or [])
                subject_kind = _memory_subject_kind(labels, row["source_type"])
                subject_name = _memory_subject_name(
                    labels=labels,
                    source_key=row["source_key"],
                    content_hash=row["content_hash"],
                    session_id=row["session_id"],
                    turn_index=row["turn_index"],
                )
                raw_excerpt = str(row["raw_excerpt"] or "")
                yield TemporalRelationBackfillRow(
                    project_id=row["project_id"],
                    subject_kind=subject_kind,
                    subject_name=subject_name,
                    predicate=row["predicate"],
                    object_kind=row["object_kind"] or "unknown",
                    object_name=row["object_name"],
                    source_kind=subject_kind,
                    source_id=subject_name,
                    raw_excerpt=raw_excerpt[:500],
                    valid_from_us=_iso_to_micros(row["valid_from"]),
                    confidence=float(row["confidence"] or 1.0),
                )


def run_backfill(args: argparse.Namespace) -> int:
    """Replay Neo4j memory/entity edges into SpacetimeDB."""
    bridge = TemporalBridge.from_env()
    if not bridge.is_available():
        raise RuntimeError(f"Temporal bridge unavailable: {bridge.disabled_reason}")

    rows = list(
        _rows_from_neo4j(
            neo4j_uri=args.neo4j_uri,
            neo4j_user=args.neo4j_user,
            neo4j_password=args.neo4j_password,
            project_id=args.project_id,
            limit=args.limit,
        )
    )
    logger.info("Prepared %d temporal relation rows for replay.", len(rows))

    if args.dry_run:
        for row in rows[: args.preview]:
            logger.info("dry-run row: %s", row)
        return 0

    written = 0
    for row in rows:
        bridge.ingest_relation(
            project_id=row.project_id,
            subject_kind=row.subject_kind,
            subject_name=row.subject_name,
            predicate=row.predicate,
            object_kind=row.object_kind,
            object_name=row.object_name,
            valid_from_us=row.valid_from_us,
            confidence=row.confidence,
            evidence={
                "sourceKind": row.source_kind,
                "sourceId": row.source_id,
                "capturedAtUs": row.valid_from_us,
                "rawExcerpt": row.raw_excerpt,
            },
        )
        written += 1
        if written % args.progress_every == 0:
            logger.info("Replayed %d/%d temporal relation rows.", written, len(rows))

    logger.info("Temporal replay complete: wrote %d rows.", written)
    return written


def parse_args() -> argparse.Namespace:
    """Parse command-line flags for the hosted temporal replay."""
    parser = argparse.ArgumentParser(
        description="Backfill hosted/public temporal retrieval rows from Neo4j memory edges."
    )
    parser.add_argument("--neo4j-uri", default=os.getenv("NEO4J_URI", "bolt://127.0.0.1:7667"))
    parser.add_argument("--neo4j-user", default=os.getenv("NEO4J_USER", "neo4j"))
    parser.add_argument("--neo4j-password", default=os.getenv("NEO4J_PASSWORD", "password"))
    parser.add_argument("--project-id", default=None, help="Optional project_id scope to replay.")
    parser.add_argument("--limit", type=int, default=None, help="Optional row limit for smoke runs.")
    parser.add_argument("--dry-run", action="store_true", help="Preview rows without writing to SpacetimeDB.")
    parser.add_argument("--preview", type=int, default=5, help="Dry-run rows to print.")
    parser.add_argument("--progress-every", type=int, default=100, help="Progress log interval.")
    return parser.parse_args()


def main() -> None:
    """CLI entrypoint."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    run_backfill(parse_args())


if __name__ == "__main__":
    main()
