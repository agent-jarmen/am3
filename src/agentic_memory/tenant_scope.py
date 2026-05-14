"""Tenant-safe storage keys shared by hosted memory components.

The public product model has two separate concepts:

* ``account_id`` is the security boundary between customer accounts.
* ``project_id`` is an optional application-level namespace inside one account.

Some lower-level stores predate hosted accounts and only expose a ``projectId``
field. Hosted code must not put a raw user-facing ``project_id`` into those
stores because two different accounts can legitimately use the same project
name. The helpers in this module build an internal storage key while preserving
the original ``project_id`` on Neo4j nodes and MCP tool schemas.
"""

from __future__ import annotations

TENANT_KEY_SEPARATOR = "\x1f"


def temporal_project_id(account_id: str | None, project_id: str | None) -> str | None:
    """Return the temporal-store project key for an account/project pair.

    Args:
        account_id: Hosted account that owns the data. When omitted, the legacy
            single-tenant key shape is preserved for local/internal MCP users.
        project_id: User-facing project namespace inside the account.

    Returns:
        ``None`` when ``project_id`` is absent, the raw ``project_id`` for
        legacy non-hosted calls, or an account-qualified key for hosted calls.
    """

    normalized_project = str(project_id or "").strip()
    if not normalized_project:
        return None

    normalized_account = str(account_id or "").strip()
    if not normalized_account:
        return normalized_project

    return f"{normalized_account}{TENANT_KEY_SEPARATOR}{normalized_project}"
