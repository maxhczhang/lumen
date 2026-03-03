"""Tests for MCP server tool registration and action dispatch."""

from __future__ import annotations

from unittest.mock import AsyncMock

from lumen.mcp_server.server import LumenMCPServer


async def test_push_state_updates_current_state():
    server = LumenMCPServer(port=19999)
    await server.push_state("app: Chrome\nwindow: Gmail")
    assert server._current_state == "app: Chrome\nwindow: Gmail"


async def test_push_state_notifies_subscriber():
    import asyncio

    server = LumenMCPServer(port=19999)
    q: asyncio.Queue = asyncio.Queue()
    server._subscribers.add(q)

    await server.push_state("app: Terminal")
    msg = q.get_nowait()
    assert msg == "app: Terminal"


async def test_dispatch_click_calls_executor():
    server = LumenMCPServer(port=19999)
    server._executor.click = AsyncMock(return_value=None)

    result = await server._dispatch_action({"type": "click", "x": 100, "y": 200})
    assert "OK" in result
    server._executor.click.assert_awaited_once_with(100, 200, "left")


async def test_dispatch_type_text_calls_executor():
    server = LumenMCPServer(port=19999)
    server._executor.type_text = AsyncMock(return_value=None)

    result = await server._dispatch_action({"type": "type_text", "text": "hello"})
    assert "OK" in result
    server._executor.type_text.assert_awaited_once_with("hello")


async def test_dispatch_unknown_action():
    server = LumenMCPServer(port=19999)
    result = await server._dispatch_action({"type": "fly"})
    assert "Unknown action" in result


async def test_dispatch_press_key():
    server = LumenMCPServer(port=19999)
    server._executor.press_key = AsyncMock(return_value=None)

    result = await server._dispatch_action({"type": "press_key", "text": "enter"})
    assert "OK" in result
    server._executor.press_key.assert_awaited_once_with("enter")
