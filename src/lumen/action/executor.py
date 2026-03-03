"""ActionExecutor — translate model commands to native OS events via pynput."""

from __future__ import annotations

import asyncio

from pynput import keyboard, mouse


class ActionExecutor:
    """Execute mouse and keyboard actions on macOS (and other platforms)."""

    def __init__(self) -> None:
        self._mouse = mouse.Controller()
        self._keyboard = keyboard.Controller()

    async def click(self, x: int, y: int, button: str = "left") -> None:
        btn = mouse.Button.left if button == "left" else mouse.Button.right
        await asyncio.get_event_loop().run_in_executor(None, self._do_click, x, y, btn)

    async def double_click(self, x: int, y: int) -> None:
        await asyncio.get_event_loop().run_in_executor(
            None, self._do_double_click, x, y
        )

    async def type_text(self, text: str) -> None:
        await asyncio.get_event_loop().run_in_executor(
            None, self._keyboard.type, text
        )

    async def press_key(self, key: str) -> None:
        await asyncio.get_event_loop().run_in_executor(
            None, self._do_press_key, key
        )

    async def scroll(self, x: int, y: int, dy: int) -> None:
        await asyncio.get_event_loop().run_in_executor(
            None, self._do_scroll, x, y, dy
        )

    # --- sync helpers (run in executor thread) ---

    def _do_click(self, x: int, y: int, button: mouse.Button) -> None:
        self._mouse.position = (x, y)
        self._mouse.click(button)

    def _do_double_click(self, x: int, y: int) -> None:
        self._mouse.position = (x, y)
        self._mouse.click(mouse.Button.left, 2)

    def _do_press_key(self, key: str) -> None:
        try:
            k = keyboard.Key[key]
        except KeyError:
            k = keyboard.KeyCode.from_char(key)
        self._keyboard.press(k)
        self._keyboard.release(k)

    def _do_scroll(self, x: int, y: int, dy: int) -> None:
        self._mouse.position = (x, y)
        self._mouse.scroll(0, dy)
