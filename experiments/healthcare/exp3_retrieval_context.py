"""Retrieval-context builders for Exp 3 pre-visit clinical focus.

Exp 3 asks a fixed answer model to prepare a clinician for a patient visit.
The answer model is intentionally kept constant; this module varies only the
chart context packet that gets sent to that model.

The fixed baselines live directly in the task JSON:
    - ``chart_snapshot`` for the older curated/debug packet
    - ``full_raw_chart_until_visit`` for the brute-force raw chart baseline

This module builds the next arms from the memory stack:
    - ``graph_only``
    - ``vector_only``
    - ``vector_rerank``
    - ``graph_vector``
    - ``graph_temporal``
    - ``graph_vector_temporal``
    - ``everything_rerank``

The implementation is patient-scoped and time-sliced. It never intentionally
retrieves facts after the task snapshot date.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, time as datetime_time
import json
import logging
import os
import time
from pathlib import Path
from typing import Any

import neo4j
import requests
from agentic_memory.server.reranking import rerank_documents

logger = logging.getLogger(__name__)

OPENROUTER_EMBEDDINGS_URL = "https://openrouter.ai/api/v1/embeddings"
DEFAULT_QUERY_EMBED_MODEL = "nvidia/llama-nemotron-embed-vl-1b-v2:free"
DEFAULT_QUERY_EMBED_DIMENSIONS = 2048


GRAPH_PATIENT_CONTEXT_CYPHER = """\
MATCH (node:Memory:Healthcare {project_id: $project_id})
WHERE node.patient_id = $patient_id
WITH node,
  coalesce(
    node.condition_start,
    node.medication_start,
    node.observation_date,
    node.encounter_start,
    node.procedure_date,
    ''
  ) AS event_date
WHERE event_date = '' OR event_date <= $snapshot_date
RETURN
  elementId(node) AS node_id,
  labels(node) AS labels,
  coalesce(node.source_type, '') AS source_type,
  coalesce(node.description, node.content, '') AS description,
  coalesce(node.content, '') AS content,
  coalesce(node.patient_id, '') AS patient_id,
  coalesce(node.encounter_id, '') AS encounter_id,
  coalesce(node.provider_id, '') AS provider_id,
  event_date,
  coalesce(node.value, '') AS value,
  coalesce(node.units, '') AS units
ORDER BY event_date DESC, source_type, description
LIMIT $limit
"""


VECTOR_PATIENT_CONTEXT_CYPHER = """\
MATCH (node:Memory:Healthcare {project_id: $project_id, patient_id: $patient_id})
WHERE node.project_id = $project_id
  AND node.patient_id = $patient_id
  AND node.embedding IS NOT NULL
WITH node, vector.similarity.cosine(node.embedding, $query_vector) AS score,
  coalesce(
    node.condition_start,
    node.medication_start,
    node.observation_date,
    node.encounter_start,
    node.procedure_date,
    ''
) AS event_date
WHERE score >= $min_score
  AND (event_date = '' OR event_date <= $snapshot_date)
RETURN
  elementId(node) AS node_id,
  score,
  labels(node) AS labels,
  coalesce(node.source_type, '') AS source_type,
  coalesce(node.description, node.content, '') AS description,
  coalesce(node.content, '') AS content,
  coalesce(node.patient_id, '') AS patient_id,
  coalesce(node.encounter_id, '') AS encounter_id,
  coalesce(node.provider_id, '') AS provider_id,
  event_date,
  coalesce(node.value, '') AS value,
  coalesce(node.units, '') AS units
ORDER BY score DESC
LIMIT $top_k
"""


SUPPORTED_RETRIEVAL_ARMS = {
    "graph_only",
    "vector_only",
    "vector_rerank",
    "graph_vector",
    "graph_temporal",
    "graph_vector_temporal",
    "everything_rerank",
}

ARM_COMPONENTS = {
    "graph_only": {"graph"},
    "vector_only": {"vector"},
    "vector_rerank": {"vector", "rerank"},
    "graph_vector": {"graph", "vector"},
    "graph_temporal": {"graph", "temporal"},
    "graph_vector_temporal": {"graph", "vector", "temporal"},
    "everything_rerank": {"graph", "vector", "temporal", "rerank"},
}


@dataclass(slots=True)
class RetrievedContext:
    """Context packet plus operational metrics for one retrieval arm."""

    context: dict[str, Any]
    metrics: dict[str, float | str | int | bool | None] = field(default_factory=dict)


class HealthcareNeo4jConnection:
    """Small Neo4j connection wrapper for standalone experiment scripts.

    The main repo ``ConnectionManager`` imports the full embedding stack as part
    of package initialization. Exp 3 retrieval only needs short-lived sessions,
    so this wrapper keeps the benchmark runnable on the Hetzner experiment box
    without requiring unrelated embedding-provider dependencies.
    """

    def __init__(self, uri: str, user: str, password: str) -> None:
        self.driver = neo4j.GraphDatabase.driver(uri, auth=(user, password))

    def session(self) -> neo4j.Session:
        """Return a Neo4j session context manager."""

        return self.driver.session()

    def close(self) -> None:
        """Close the underlying Neo4j driver."""

        self.driver.close()


class OpenRouterQueryEmbedder:
    """Query embedder for Exp 3 vector arms.

    The healthcare corpus vectors were built with Nemotron VL 1B V2. Exp 3
    therefore embeds retrieval queries with the same model family through
    OpenRouter.
    """

    def __init__(
        self,
        *,
        api_key: str,
        model: str = DEFAULT_QUERY_EMBED_MODEL,
        base_url: str = OPENROUTER_EMBEDDINGS_URL,
        dimensions: int = DEFAULT_QUERY_EMBED_DIMENSIONS,
        timeout_s: float = 60.0,
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.base_url = base_url
        self.dimensions = dimensions
        self.timeout_s = timeout_s

    def embed_with_metrics(self, text: str) -> tuple[list[float], dict[str, float]]:
        """Return one embedding vector plus operational metrics.

        OpenRouter occasionally returns a syntactically valid response without
        the embedding payload for the free Nemotron endpoint. A single empty
        response should not kill a long healthcare arm after many completed
        model calls, so transient empty/429/5xx responses get a short retry
        budget before the benchmark fails hard.
        """

        last_error = ""
        payload: dict[str, Any] = {}
        vector: list[float] | None = None
        for attempt in range(1, 5):
            response = requests.post(
                self.base_url,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json={"model": self.model, "input": text, "dimensions": self.dimensions},
                timeout=self.timeout_s,
            )
            if response.status_code != 200:
                last_error = (
                    "OpenRouter embedding request failed "
                    f"status={response.status_code} body={response.text[:400]}"
                )
                if response.status_code in {408, 409, 425, 429} or response.status_code >= 500:
                    logger.warning("%s; retrying attempt %s/4", last_error, attempt)
                    time.sleep(min(2 ** attempt, 10))
                    continue
                raise RuntimeError(last_error)

            payload = response.json()
            data = payload.get("data") or []
            if data and data[0].get("embedding") is not None:
                vector = list(data[0]["embedding"])
                break

            last_error = (
                "OpenRouter embedding response did not include an embedding "
                f"body={json.dumps(payload, ensure_ascii=False)[:400]}"
            )
            logger.warning("%s; retrying attempt %s/4", last_error, attempt)
            time.sleep(min(2 ** attempt, 10))

        if vector is None:
            raise RuntimeError(last_error or "OpenRouter embedding response did not include an embedding.")
        if len(vector) != self.dimensions:
            raise RuntimeError(
                f"OpenRouter returned {len(vector)} dimensions; expected {self.dimensions}."
            )
        usage = payload.get("usage") or {}
        return vector, {
            "query_prompt_tokens": float(usage.get("prompt_tokens", 0) or 0),
            "query_total_tokens": float(usage.get("total_tokens", 0) or 0),
            "query_embedding_cost_usd": float(usage.get("cost", 0) or 0),
            "query_text_chars": float(len(text)),
            "query_embedding_dimensions": float(len(vector)),
        }


def build_query_embedder() -> OpenRouterQueryEmbedder:
    """Build the Nemotron query embedder used by Exp 3 vector arms."""

    api_key = os.getenv("OPENROUTER_API_KEY") or os.getenv("openrouter_api_key")
    if not api_key:
        raise ValueError("OPENROUTER_API_KEY or openrouter_api_key is required for vector arms.")
    return OpenRouterQueryEmbedder(
        api_key=api_key,
        model=os.getenv("HEALTHCARE_QUERY_EMBED_MODEL", DEFAULT_QUERY_EMBED_MODEL),
        base_url=os.getenv("OPENROUTER_EMBEDDINGS_URL", OPENROUTER_EMBEDDINGS_URL),
        dimensions=int(os.getenv("HEALTHCARE_QUERY_EMBED_DIMENSIONS", str(DEFAULT_QUERY_EMBED_DIMENSIONS))),
    )


def load_env_file(env_file: str | Path | None) -> None:
    """Load dotenv-style values into ``os.environ`` without overwriting values.

    Args:
        env_file: Optional path to the healthcare experiment env file.

    This is used for query embeddings and reranking, whose existing helper
    functions read process environment variables directly.
    """

    if env_file is None:
        return
    path = Path(env_file)
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def load_selected_env_keys(env_file: str | Path | None, keys: set[str]) -> None:
    """Load only selected dotenv keys without overwriting existing env values.

    Args:
        env_file: Optional dotenv-style file.
        keys: Environment variable names allowed to be imported.

    This is useful when a broad repo-root `.env` contains service settings that
    overlap with an experiment-specific `.env`. Exp 3 only needs temporal
    bridge keys from the repo-root file.
    """

    if env_file is None:
        return
    path = Path(env_file)
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        normalized_key = key.strip()
        if normalized_key in keys:
            os.environ.setdefault(normalized_key, value.strip().strip('"').strip("'"))


def build_neo4j_connection() -> HealthcareNeo4jConnection:
    """Create a Neo4j connection from environment variables.

    Returns:
        Configured synchronous ``ConnectionManager``.
    """

    uri = os.getenv("NEO4J_URI", "bolt://127.0.0.1:7687")
    user = os.getenv("NEO4J_USER") or os.getenv("NEO4J_USERNAME") or "neo4j"
    password = os.getenv("NEO4J_PASSWORD", "password")
    return HealthcareNeo4jConnection(uri, user, password)


def _parse_as_of_to_micros(value: str | None) -> int | None:
    """Convert a YYYY-MM-DD or ISO datetime string into epoch microseconds."""

    if not value:
        return None
    text = value.strip()
    try:
        if len(text) == 10:
            dt = datetime.combine(datetime.fromisoformat(text).date(), datetime_time.min, tzinfo=UTC)
        else:
            dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=UTC)
        return int(dt.timestamp() * 1_000_000)
    except ValueError:
        return None


def build_visit_prep_query(task: dict[str, Any]) -> str:
    """Build the semantic query used by vector/rerank arms.

    Args:
        task: One Exp 3 task.

    Returns:
        Natural-language query that describes the visit-prep information need.
    """

    return (
        "Prepare for a primary care or follow-up visit. Find prior chart facts "
        "for this patient that should influence visit priorities, follow-up "
        "questions, unresolved problems, abnormal observations, medications, "
        "procedures, encounters, and missed review items. "
        f"Visit question: {task.get('question', '')}"
    )


def _row_to_context_item(row: dict[str, Any], *, source: str) -> dict[str, Any]:
    """Convert one Neo4j row into a compact context item."""

    description = str(row.get("description") or row.get("content") or "").strip()
    item = {
        "source": source,
        "node_id": row.get("node_id"),
        "labels": row.get("labels") or [],
        "source_type": row.get("source_type") or "",
        "description": description,
        "event_date": row.get("event_date") or "",
        "encounter_id": row.get("encounter_id") or "",
        "provider_id": row.get("provider_id") or "",
        "value": row.get("value") or "",
        "units": row.get("units") or "",
    }
    if row.get("score") is not None:
        item["score"] = float(row["score"])
    return item


def _item_key(item: dict[str, Any]) -> tuple[str, str, str, str]:
    """Return a stable dedupe key for retrieved chart-context items."""

    return (
        str(item.get("node_id") or ""),
        str(item.get("source_type") or ""),
        str(item.get("description") or ""),
        str(item.get("event_date") or ""),
    )


def _dedupe_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Preserve first occurrence of each retrieved chart item."""

    seen: set[tuple[str, str, str, str]] = set()
    deduped: list[dict[str, Any]] = []
    for item in items:
        key = _item_key(item)
        if key in seen:
            continue
        seen.add(key)
        deduped.append(item)
    return deduped


def _serialize_item_for_rerank(item: dict[str, Any]) -> str:
    """Serialize one context item into the document text sent to rerankers."""

    fields = [
        f"source={item.get('source', '')}",
        f"type={item.get('source_type', '')}",
        f"date={item.get('event_date', '')}",
        f"description={item.get('description', '')}",
    ]
    if item.get("value") not in (None, ""):
        fields.append(f"value={item.get('value')} {item.get('units', '')}".strip())
    return " | ".join(fields)


def _apply_rerank(
    *,
    query: str,
    items: list[dict[str, Any]],
    candidate_limit: int,
    return_limit: int,
) -> tuple[list[dict[str, Any]], dict[str, float | str | bool | None]]:
    """Apply the shared reranker to context items."""

    candidates = items[:candidate_limit]
    documents = [_serialize_item_for_rerank(item) for item in candidates]
    response = rerank_documents(query, documents, high_stakes=False)
    metrics: dict[str, float | str | bool | None] = {
        "reranker_applied": bool(response.applied),
        "reranker_abstained": bool(response.abstained),
        "reranker_top_score": float(response.top_score or 0.0),
        "reranker_candidate_count": float(len(candidates)),
        "reranker_return_limit": float(return_limit),
        "reranker_provider": response.provider,
        "reranker_model": response.model,
        "reranker_fallback_reason": response.fallback_reason,
    }
    if not response.applied or response.abstained:
        return candidates[:return_limit], metrics

    by_index = {score.index: score.relevance_score for score in response.scores}
    reranked: list[dict[str, Any]] = []
    for index, item in enumerate(candidates):
        enriched = dict(item)
        enriched["rerank_score"] = float(by_index.get(index, 0.0))
        reranked.append(enriched)
    reranked.sort(key=lambda item: -float(item.get("rerank_score", 0.0) or 0.0))
    return reranked[:return_limit], metrics


def _retrieve_graph_items(
    conn: HealthcareNeo4jConnection,
    *,
    task: dict[str, Any],
    project_id: str,
    limit: int,
) -> tuple[list[dict[str, Any]], dict[str, float]]:
    """Retrieve patient-scoped chart facts from Neo4j graph properties."""

    started = time.perf_counter()
    with conn.session() as session:
        rows = [
            dict(record)
            for record in session.run(
                GRAPH_PATIENT_CONTEXT_CYPHER,
                project_id=project_id,
                patient_id=task["patient_id"],
                snapshot_date=task["snapshot_date"],
                limit=limit,
            )
        ]
    latency_ms = (time.perf_counter() - started) * 1000.0
    return [_row_to_context_item(row, source="graph") for row in rows], {
        "graph_query_latency_ms": latency_ms,
        "graph_item_count": float(len(rows)),
    }


def _retrieve_vector_items(
    conn: HealthcareNeo4jConnection,
    *,
    task: dict[str, Any],
    project_id: str,
    top_k: int,
    min_score: float,
) -> tuple[list[dict[str, Any]], dict[str, float]]:
    """Retrieve patient-scoped chart facts via the healthcare vector index."""

    query = build_visit_prep_query(task)
    embedder = build_query_embedder()
    embed_started = time.perf_counter()
    query_vector, embed_metrics = embedder.embed_with_metrics(query)
    embedding_latency_ms = (time.perf_counter() - embed_started) * 1000.0

    graph_started = time.perf_counter()
    with conn.session() as session:
        rows = [
            dict(record)
            for record in session.run(
                VECTOR_PATIENT_CONTEXT_CYPHER,
                project_id=project_id,
                patient_id=task["patient_id"],
                snapshot_date=task["snapshot_date"],
                query_vector=query_vector,
                top_k=top_k,
                min_score=min_score,
            )
        ]
    graph_latency_ms = (time.perf_counter() - graph_started) * 1000.0
    metrics: dict[str, float] = {
        **embed_metrics,
        "embedding_latency_ms": embedding_latency_ms,
        "vector_query_latency_ms": graph_latency_ms,
        "vector_item_count": float(len(rows)),
        "vector_top_k": float(top_k),
        "vector_min_score": float(min_score),
    }
    return [_row_to_context_item(row, source="vector") for row in rows], metrics


def _retrieve_temporal_items(
    *,
    bridge: Any,
    task: dict[str, Any],
    project_id: str,
    max_edges: int,
    half_life_hours: float,
) -> tuple[list[dict[str, Any]], dict[str, float | bool]]:
    """Retrieve patient-scoped temporal rows from SpacetimeDB."""

    if bridge is None or not bridge.is_available():
        return [], {"temporal_available": False, "temporal_item_count": 0.0}

    started = time.perf_counter()
    try:
        payload = bridge.retrieve(
            project_id=project_id,
            seed_entities=[{"kind": "patient", "name": task["patient_id"]}],
            as_of_us=_parse_as_of_to_micros(task["snapshot_date"]),
            half_life_hours=half_life_hours,
            max_edges=max_edges,
        )
    except Exception as exc:
        logger.warning("Temporal retrieval failed; continuing without temporal rows: %s", exc)
        return [], {
            "temporal_available": False,
            "temporal_error": str(exc),
            "temporal_latency_ms": (time.perf_counter() - started) * 1000.0,
            "temporal_item_count": 0.0,
            "temporal_half_life_hours": float(half_life_hours),
            "temporal_max_edges": float(max_edges),
        }
    latency_ms = (time.perf_counter() - started) * 1000.0
    rows = payload.get("results") or []
    items: list[dict[str, Any]] = []
    for row in rows:
        item = {
            "source": "temporal",
            "node_id": row.get("id") or row.get("edge_id") or "",
            "labels": ["Temporal"],
            "source_type": row.get("predicate") or row.get("kind") or "temporal_edge",
            "description": row.get("object_name") or row.get("target") or row.get("description") or "",
            "event_date": row.get("valid_time") or row.get("event_time") or row.get("date") or "",
            "encounter_id": row.get("encounter_id") or "",
            "provider_id": row.get("provider_id") or "",
            "value": row.get("value") or "",
            "units": row.get("units") or "",
            "temporal_score": float(row.get("score", 0.0) or 0.0),
        }
        items.append(item)
    return items, {
        "temporal_available": True,
        "temporal_latency_ms": latency_ms,
        "temporal_item_count": float(len(items)),
        "temporal_half_life_hours": float(half_life_hours),
        "temporal_max_edges": float(max_edges),
    }


def build_exp3_retrieval_context(
    *,
    conn: HealthcareNeo4jConnection,
    task: dict[str, Any],
    arm: str,
    project_id: str,
    bridge: Any = None,
    graph_limit: int = 40,
    vector_top_k: int = 40,
    vector_min_score: float = 0.0,
    temporal_max_edges: int = 40,
    temporal_half_life_hours: float = 168.0,
    rerank_candidate_limit: int = 60,
    rerank_return_limit: int = 24,
) -> RetrievedContext:
    """Build one retrieval-arm chart context packet for Exp 3.

    Args:
        conn: Neo4j connection manager.
        task: Exp 3 task containing ``patient_id`` and ``snapshot_date``.
        arm: Retrieval arm name.
        project_id: Healthcare corpus project id in Neo4j.
        bridge: Optional temporal bridge for temporal arms.
        graph_limit: Max graph rows to use.
        vector_top_k: Max vector rows to retrieve.
        vector_min_score: Minimum vector score.
        temporal_max_edges: Max temporal rows to hydrate.
        temporal_half_life_hours: Temporal decay half-life.
        rerank_candidate_limit: Number of candidate snippets sent to reranker.
        rerank_return_limit: Max snippets kept after reranking.

    Returns:
        Retrieved context packet and operational metrics.
    """

    if arm not in SUPPORTED_RETRIEVAL_ARMS:
        raise ValueError(f"Unsupported Exp 3 retrieval arm: {arm}")
    components = ARM_COMPONENTS[arm]

    all_items: list[dict[str, Any]] = []
    metrics: dict[str, float | str | int | bool | None] = {
        "retrieval_arm": arm,
        "patient_id": task.get("patient_id"),
        "snapshot_date": task.get("snapshot_date"),
    }

    if "graph" in components:
        graph_items, graph_metrics = _retrieve_graph_items(
            conn,
            task=task,
            project_id=project_id,
            limit=graph_limit,
        )
        all_items.extend(graph_items)
        metrics.update(graph_metrics)

    if "vector" in components:
        vector_items, vector_metrics = _retrieve_vector_items(
            conn,
            task=task,
            project_id=project_id,
            top_k=vector_top_k,
            min_score=vector_min_score,
        )
        all_items.extend(vector_items)
        metrics.update(vector_metrics)

    if "temporal" in components:
        temporal_items, temporal_metrics = _retrieve_temporal_items(
            bridge=bridge,
            task=task,
            project_id=project_id,
            max_edges=temporal_max_edges,
            half_life_hours=temporal_half_life_hours,
        )
        all_items.extend(temporal_items)
        metrics.update(temporal_metrics)

    deduped = _dedupe_items(all_items)
    query = build_visit_prep_query(task)
    if "rerank" in components:
        deduped, rerank_metrics = _apply_rerank(
            query=query,
            items=deduped,
            candidate_limit=rerank_candidate_limit,
            return_limit=rerank_return_limit,
        )
        metrics.update(rerank_metrics)

    packet = {
        "patient_id": task.get("patient_id"),
        "snapshot_date": task.get("snapshot_date"),
        "retrieval_arm": arm,
        "query": query,
        "retrieved_items": deduped,
    }
    metrics["retrieved_item_count"] = float(len(deduped))
    metrics["context_chars"] = float(len(json.dumps(packet, separators=(",", ":"), sort_keys=True)))
    return RetrievedContext(context=packet, metrics=metrics)
