"""Merge a source backend env file into the active Sprite runtime env.

This helper exists for the Sprites migration path. The source VM env contains
provider keys and hosted runtime feature flags that should move with the data,
while the Sprite env contains infrastructure addresses that must stay local to
the Sprite, such as the bundled Neo4j container and SpacetimeDB listener.
"""

from __future__ import annotations

import shlex
from pathlib import Path


ACTIVE_ENV = Path("/etc/agentic-memory/am-server.env")
IMPORTED_ENV = Path("/etc/agentic-memory/am-server.env.imported")

SPRITE_LOCAL_KEYS = {
    "AM_SERVER_HOST",
    "AM_SERVER_PORT",
    "AM_SERVER_EXTERNAL_PORT",
    "AM_SERVER_BIND_ADDRESS",
    "AGENTIC_MEMORY_HOSTED_BASE_URL",
    "AM_PUBLIC_BASE_URL",
    "NEO4J_URI",
    "NEO4J_USER",
    "NEO4J_PASSWORD",
    "NEO4J_HTTP_BIND_ADDRESS",
    "NEO4J_BOLT_BIND_ADDRESS",
    "STDB_URI",
    "STDB_MODULE_NAME",
    "STDB_BINDINGS_MODULE",
    "STDB_TOKEN",
    "GOOGLE_GENAI_USE_VERTEXAI",
    "GOOGLE_CLOUD_PROJECT",
    "GOOGLE_CLOUD_LOCATION",
}

COMMA_MERGED_KEYS = {
    "AM_SERVER_API_KEYS",
    "AM_SERVER_PUBLIC_MCP_API_KEYS",
    "AM_SERVER_INTERNAL_MCP_API_KEYS",
}


def parse_env(path: Path) -> dict[str, str]:
    """Parse the simple KEY=VALUE env files used by the migration scripts."""

    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        values[key.strip()] = value
    return values


def ordered_keys(*paths: Path, merged: dict[str, str]) -> list[str]:
    """Keep env output stable by preserving the first-seen key order."""

    order: list[str] = []
    for path in paths:
        for raw_line in path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if line and not line.startswith("#") and "=" in line:
                key = line.split("=", 1)[0].strip()
                if key not in order:
                    order.append(key)
    for key in merged:
        if key not in order:
            order.append(key)
    return order


def merge_comma_values(*values: str) -> str:
    """Merge comma-separated API key lists without duplicating values."""

    merged: list[str] = []
    for value in values:
        for part in value.split(","):
            item = part.strip()
            if item and item not in merged:
                merged.append(item)
    return ",".join(merged)


def main() -> None:
    """Write the merged Sprite runtime env back to ``ACTIVE_ENV``."""

    active = parse_env(ACTIVE_ENV)
    imported = parse_env(IMPORTED_ENV)
    merged = dict(active)

    for key, value in imported.items():
        if key not in SPRITE_LOCAL_KEYS and value:
            merged[key] = value

    for key in COMMA_MERGED_KEYS:
        combined = merge_comma_values(active.get(key, ""), imported.get(key, ""))
        if combined:
            merged[key] = combined

    # The source VM declared Groq as the extraction provider but left the
    # generic extraction key blank. The backend checks the generic key.
    if not merged.get("EXTRACTION_LLM_API_KEY") and merged.get("GROQ_API_KEY"):
        merged["EXTRACTION_LLM_API_KEY"] = merged["GROQ_API_KEY"]

    lines = [
        "# Merged Sprite runtime env.",
        "# Sprite-local addresses are preserved; source provider/runtime keys are migrated.",
    ]
    for key in ordered_keys(ACTIVE_ENV, IMPORTED_ENV, merged=merged):
        if key in merged:
            lines.append(f"{key}={shlex.quote(merged[key])}")

    ACTIVE_ENV.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
