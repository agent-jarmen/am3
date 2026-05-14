"""Configuration helpers for the desktop shell."""

from __future__ import annotations

import os
from dataclasses import dataclass, field


def _default_host() -> str:
    return os.environ.get("DESKTOP_SHELL_HOST", "127.0.0.1")


def _default_port() -> int:
    return int(os.environ.get("DESKTOP_SHELL_PORT", "3030"))


def _default_backend_url() -> str:
    return os.environ.get("DESKTOP_SHELL_BACKEND_URL", os.environ.get("AM_SERVER_URL", "http://127.0.0.1:8765"))


def _default_backend_api_key() -> str:
    return os.environ.get("DESKTOP_SHELL_API_KEY", os.environ.get("AM_SERVER_API_KEY", ""))


def _default_openrouter_api_key() -> str:
    return os.environ.get(
        "OPENROUTER_API_KEY",
        os.environ.get("WORKSPACE_STAGING_OPENROUTER_API_KEY", ""),
    )


def _default_openrouter_model() -> str:
    return os.environ.get("OPENROUTER_MODEL", "openrouter/free")


@dataclass(frozen=True)
class ShellSettings:
    """Runtime settings for the local shell.

    The desktop shell owns browser-facing secrets and provider settings. React
    calls shell routes, and the shell decides whether to proxy to the backend,
    call a provider directly, or fall back to local deterministic behavior.
    """

    host: str = field(default_factory=_default_host)
    port: int = field(default_factory=_default_port)
    backend_url: str = field(default_factory=_default_backend_url)
    backend_api_key: str = field(default_factory=_default_backend_api_key)
    openrouter_api_key: str = field(default_factory=_default_openrouter_api_key)
    openrouter_model: str = field(default_factory=_default_openrouter_model)
