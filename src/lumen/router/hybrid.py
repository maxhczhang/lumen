"""HybridRouter — prefer native MCP connectors, fall back to vision layer."""

from __future__ import annotations

# Registry of apps with known native MCP connectors.
# Keys are lowercase app names; values are connector identifiers.
_NATIVE_CONNECTORS: dict[str, str] = {
    "figma": "figma-mcp",
    "gmail": "gmail-mcp",
    "slack": "slack-mcp",
    "notion": "notion-mcp",
    "github": "github-mcp",
}


class HybridRouter:
    """Route vision requests to native connectors when available."""

    def __init__(self, extra_connectors: dict[str, str] | None = None) -> None:
        self._registry: dict[str, str] = dict(_NATIVE_CONNECTORS)
        if extra_connectors:
            self._registry.update(extra_connectors)

    def route(self, app_name: str) -> str:
        """Return ``"native"`` if a connector exists for *app_name*, else ``"vision"``."""
        return "native" if app_name.lower() in self._registry else "vision"

    def connector_id(self, app_name: str) -> str | None:
        """Return the connector identifier for *app_name*, or ``None``."""
        return self._registry.get(app_name.lower())

    def register(self, app_name: str, connector_id: str) -> None:
        """Register a new native connector at runtime."""
        self._registry[app_name.lower()] = connector_id
