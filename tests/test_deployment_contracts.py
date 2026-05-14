"""Deployment contract tests for hosted tenant isolation.

These tests intentionally inspect text/config files instead of starting Docker
or systemd. The 2026-04 hosted tenant incident included a code fix whose env
vars did not reach every deployment surface, so the repo now keeps a small
contract test around the names operators must see and set.
"""

from __future__ import annotations

from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]


def _read(path: str) -> str:
    """Read one repo file as UTF-8 text for deployment contract assertions."""

    return (REPO_ROOT / path).read_text(encoding="utf-8")


def test_compose_forwards_account_tenant_env_vars() -> None:
    """Compose deployments must forward the hosted account-routing env vars."""

    compose = _read("docker-compose.prod.yml")

    assert "AM_SERVER_PUBLIC_MCP_KEY_ACCOUNT_IDS" in compose
    assert "AM_OPERATOR_ACCOUNT_IDS" in compose
    assert "NEO4J_OPERATOR_URI" in compose
    assert "NEO4J_OPERATOR_USER" in compose
    assert "NEO4J_OPERATOR_PASSWORD" in compose


def test_deployment_templates_use_account_not_workspace_operator_allowlist() -> None:
    """Deployment docs/templates must not reintroduce workspace-based routing."""

    checked_paths = [
        ".env.production.example",
        "deploy/systemd/am-server.env.example",
        "deploy/sprites/am-server.env.sprite.example",
        "docs/openclaw/DEPLOYMENT_RUNBOOK.md",
    ]

    for path in checked_paths:
        text = _read(path)
        assert "AM_OPERATOR_ACCOUNT_IDS" in text, path
        assert "AM_OPERATOR_WORKSPACE_IDS" not in text, path

