"""Operator/private Neo4j routing by authenticated account.

Only accounts listed in ``AM_OPERATOR_ACCOUNT_IDS`` use the Bolt target
from ``NEO4J_OPERATOR_URI`` (plus optional operator-specific credentials).
All other accounts continue to use the process-default ``NEO4J_URI`` graph.

This is intentionally narrow: one public/shared graph plus one private operator
graph. It is not a generic per-tenant database router. The tenant boundary
inside the shared graph remains ``account_id``; ``workspace_id`` and
``project_id`` are application concepts inside an account and must not decide
which physical graph a request can reach.
"""

from __future__ import annotations

import os
from functools import lru_cache


def _split_ids(raw: str) -> frozenset[str]:
    parts = [p.strip() for p in raw.replace(",", " ").split() if p.strip()]
    return frozenset(parts)


@lru_cache(maxsize=1)
def operator_account_ids() -> frozenset[str]:
    """Account ids that should use the operator Neo4j private database."""

    return _split_ids(os.environ.get("AM_OPERATOR_ACCOUNT_IDS", ""))


def operator_workspace_ids() -> frozenset[str]:
    """Deprecated compatibility alias for older diagnostics/tests.

    Returns:
        The same values as :func:`operator_account_ids`. New code should use
        account terminology because workspace ids are not tenant boundaries.
    """

    return operator_account_ids()


def operator_neo4j_configured() -> bool:
    """Return True when a separate operator Bolt URI is set."""

    return bool(os.environ.get("NEO4J_OPERATOR_URI", "").strip())


def use_operator_neo4j(account_id: str | None) -> bool:
    """Return True if this account should use the operator Neo4j target."""

    if not operator_neo4j_configured():
        return False
    return str(account_id or "").strip() in operator_account_ids()


def operator_neo4j_credentials() -> tuple[str, str, str]:
    """Return (uri, user, password) for the operator graph.

    Raises:
        RuntimeError: When ``NEO4J_OPERATOR_URI`` is unset (caller should guard).
    """

    uri = os.environ.get("NEO4J_OPERATOR_URI", "").strip()
    if not uri:
        raise RuntimeError("NEO4J_OPERATOR_URI is not set")
    user = (
        os.environ.get("NEO4J_OPERATOR_USER", "").strip()
        or os.environ.get("NEO4J_USER", "").strip()
        or os.environ.get("NEO4J_USERNAME", "").strip()
        or "neo4j"
    )
    password = os.environ.get("NEO4J_OPERATOR_PASSWORD", "").strip() or os.environ.get(
        "NEO4J_PASSWORD", ""
    )
    return uri, user, password
