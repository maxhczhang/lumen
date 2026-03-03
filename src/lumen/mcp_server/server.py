"""MCP server — exposes screen state as a subscribable resource and action tool."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from mcp.server import Server
from mcp.server.sse import SseServerTransport
from mcp.types import (
    Resource,
    TextContent,
    Tool,
)
from starlette.applications import Starlette
from starlette.routing import Mount, Route

from lumen.action.executor import ActionExecutor
from lumen.config import config

logger = logging.getLogger(__name__)

SCREEN_RESOURCE_URI = "screen://current"


class LumenMCPServer:
    """MCP server that streams structured screen state to reasoning models."""

    def __init__(self, port: int | None = None) -> None:
        self.port = port or config.mcp_port
        self._server = Server("lumen")
        self._executor = ActionExecutor()
        self._current_state: str = "(no screen state yet)"
        self._subscribers: set[asyncio.Queue] = set()

        self._register_handlers()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def push_state(self, description: str) -> None:
        """Push a new screen state description; notifies all subscribers."""
        self._current_state = description
        for q in list(self._subscribers):
            try:
                q.put_nowait(description)
            except asyncio.QueueFull:
                pass

    def build_starlette_app(self) -> Starlette:
        """Build the ASGI app with SSE transport mounted."""
        sse = SseServerTransport("/messages/")

        async def handle_sse(request):
            async with sse.connect_sse(
                request.scope, request.receive, request._send
            ) as streams:
                await self._server.run(
                    streams[0], streams[1], self._server.create_initialization_options()
                )

        return Starlette(
            routes=[
                Route("/sse", endpoint=handle_sse),
                Mount("/messages/", app=sse.handle_post_message),
            ]
        )

    # ------------------------------------------------------------------
    # MCP handler registration
    # ------------------------------------------------------------------

    def _register_handlers(self) -> None:
        server = self._server

        @server.list_resources()
        async def list_resources() -> list[Resource]:
            return [
                Resource(
                    uri=SCREEN_RESOURCE_URI,
                    name="Current Screen State",
                    description=(
                        "Structured text description of the current screen, updated in real time."
                    ),
                    mimeType="text/plain",
                )
            ]

        @server.read_resource()
        async def read_resource(uri: str) -> str:
            if uri == SCREEN_RESOURCE_URI:
                return self._current_state
            raise ValueError(f"Unknown resource: {uri}")

        @server.list_tools()
        async def list_tools() -> list[Tool]:
            return [
                Tool(
                    name="get_screen_state",
                    description="Return the current structured text description of the screen.",
                    inputSchema={"type": "object", "properties": {}, "required": []},
                ),
                Tool(
                    name="execute_action",
                    description="Execute a mouse or keyboard action on the screen.",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "type": {
                                "type": "string",
                                "enum": [
                                    "click", "double_click", "type_text", "press_key", "scroll"
                                ],
                                "description": "Action type",
                            },
                            "x": {"type": "integer", "description": "X coordinate (click/scroll)"},
                            "y": {"type": "integer", "description": "Y coordinate (click/scroll)"},
                            "button": {
                                "type": "string",
                                "enum": ["left", "right"],
                                "description": "Mouse button (click only)",
                                "default": "left",
                            },
                            "text": {"type": "string", "description": "Text to type or key name"},
                            "dy": {"type": "integer", "description": "Scroll delta (scroll only)"},
                        },
                        "required": ["type"],
                    },
                ),
            ]

        @server.call_tool()
        async def call_tool(name: str, arguments: dict[str, Any]) -> list[TextContent]:
            if name == "get_screen_state":
                return [TextContent(type="text", text=self._current_state)]

            if name == "execute_action":
                result = await self._dispatch_action(arguments)
                return [TextContent(type="text", text=result)]

            raise ValueError(f"Unknown tool: {name}")

    async def _dispatch_action(self, args: dict[str, Any]) -> str:
        action_type = args.get("type")
        try:
            if action_type == "click":
                await self._executor.click(args["x"], args["y"], args.get("button", "left"))
            elif action_type == "double_click":
                await self._executor.double_click(args["x"], args["y"])
            elif action_type == "type_text":
                await self._executor.type_text(args["text"])
            elif action_type == "press_key":
                await self._executor.press_key(args["text"])
            elif action_type == "scroll":
                await self._executor.scroll(args["x"], args["y"], args.get("dy", -3))
            else:
                return f"Unknown action type: {action_type}"
            return f"OK: {action_type} executed"
        except Exception as exc:
            return f"Error executing {action_type}: {exc}"
