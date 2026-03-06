"""FastMCP server — Lumen v2 ambient display layer.

9 tools for reading any window, OCR, input actions, and change detection.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import TYPE_CHECKING


from mcp.server.fastmcp import FastMCP

from ..ax.reader import read_app_by_pid, read_frontmost_app
from ..ax.serializer import snapshot_to_compact_text
from ..ocr.engine import ocr_region, ocr_result_to_text, ocr_window
from ..windows import find_window, list_windows

logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    from ..orchestrator import StateBus

_state_bus: StateBus | None = None


def set_state_bus(bus: StateBus) -> None:
    global _state_bus
    _state_bus = bus


mcp = FastMCP("lumen")


# ── Helpers ──────────────────────────────────────────────────


async def _resolve_window(query: str):
    """Find window by name or owner substring. Returns WindowInfo or None."""
    loop = asyncio.get_event_loop()
    w = await loop.run_in_executor(None, find_window, None, query)
    if w is None:
        w = await loop.run_in_executor(None, find_window, query, None)
    return w


# ── Tools ────────────────────────────────────────────────────


@mcp.tool()
async def lumen_list_windows() -> str:
    """List all visible windows with their app names, titles, and sizes.
    Use this first to see what's on screen before reading or interacting
    with a specific window. Returns one line per window.
    """
    loop = asyncio.get_event_loop()
    windows = await loop.run_in_executor(None, list_windows)
    if not windows:
        return "No windows found"

    lines = []
    for w in windows:
        _, _, bw, bh = w.bounds
        title = f': "{w.window_name}"' if w.window_name else ""
        lines.append(f"[{w.window_id}] {w.owner_name}{title} ({int(bw)}x{int(bh)})")
    return "\n".join(lines)


@mcp.tool()
async def get_screen_state(window: str | None = None) -> str:
    """Get the current screen state as structured text. MUCH faster than a screenshot.

    Returns every visible UI element (buttons, text fields, labels, menus) with
    their roles, titles, values, and states (focused, enabled, selected).
    Costs ~0 tokens of vision — pure text. Use this BEFORE taking a screenshot
    to check UI state, verify actions succeeded, or find elements to interact with.

    Args:
        window: Optional app name or window title to target (e.g. "Chrome",
                "Twitter"). If omitted, reads the focused app.
    """
    loop = asyncio.get_event_loop()

    w = None
    if window:
        w = await _resolve_window(window)
        if w is None:
            return f"No window found matching '{window}'"
        snapshot = await loop.run_in_executor(
            None, read_app_by_pid, w.owner_pid
        )
    else:
        snapshot = await loop.run_in_executor(None, read_frontmost_app)

    if snapshot.root:
        text = snapshot_to_compact_text(snapshot)

        # For browsers, AX only returns chrome-level info (tabs, URL bar).
        # Auto-include fast OCR to capture actual web content.
        is_browser_app = w is not None and _is_browser(w)
        if is_browser_app or snapshot.element_count < 30:
            try:
                target = w if w is not None else await _resolve_window(snapshot.app_name)
                if target is not None:
                    ocr_result = await loop.run_in_executor(
                        None, ocr_window, target, "fast"
                    )
                    ocr_text = ocr_result_to_text(ocr_result)
                    del ocr_result  # free OCR regions immediately
                    text += f"\n\n--- OCR Content ---\n{ocr_text}"
            except Exception as e:
                logger.debug("Auto-OCR failed: %s", e)
                text += (
                    f"\n\n[Note: Only {snapshot.element_count} elements found. "
                    "Use lumen_ocr_window() to read visible text.]"
                )

        return text
    return f"App: {snapshot.app_name} (AX unavailable — check permissions)"


@mcp.tool()
async def get_screen_description() -> str:
    """Describe visual content on screen using local vision model (~1-3s).

    Only use when get_screen_state is insufficient — i.e. for images, charts,
    graphs, diagrams, or custom-rendered canvas content that has no text labels.
    Standard UI elements (buttons, menus, text fields) are better captured by
    get_screen_state which is instant.
    """
    from ..capture.frame import capture_frame
    from ..vision.ollama import describe_screen

    loop = asyncio.get_event_loop()
    try:
        _, frame = await loop.run_in_executor(None, capture_frame)
        description = await describe_screen(frame)
        del frame
        return description
    except Exception as e:
        return f"vision failed: {e}"


@mcp.tool()
async def lumen_ocr_window(window: str, accurate: bool = False) -> str:
    """Extract all text from a window using on-device OCR (~100-250ms).

    USE THIS for web content, social media feeds, articles, documents —
    anything where the accessibility tree doesn't expose the text content.
    Returns text organized by position (top to bottom, left to right).

    Args:
        window: App name or window title substring (e.g. "Chrome", "Twitter").
        accurate: Use accurate mode (default). Set False for faster but less precise.
    """
    w = await _resolve_window(window)
    if w is None:
        return f"No window found matching '{window}'"

    level = "accurate" if accurate else "fast"
    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(None, ocr_window, w, level)
    return ocr_result_to_text(result)


@mcp.tool()
async def lumen_ocr_region(
    window: str,
    x: float,
    y: float,
    width: float,
    height: float,
) -> str:
    """OCR a specific region within a window. Faster than full-window OCR.

    Use when you know which area to read (e.g., the main content area,
    a sidebar, a specific panel). Coordinates are fractions of the window
    dimensions (0.0 to 1.0).

    Args:
        window: App name or window title substring.
        x: Left edge as fraction of window width (0.0-1.0).
        y: Top edge as fraction of window height (0.0-1.0).
        width: Region width as fraction (0.0-1.0).
        height: Region height as fraction (0.0-1.0).
    """
    w = await _resolve_window(window)
    if w is None:
        return f"No window found matching '{window}'"

    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(
        None, ocr_region, w, x, y, width, height
    )
    return ocr_result_to_text(result)


@mcp.tool()
async def lumen_click(x: float, y: float, window: str | None = None) -> str:
    """Click at a position on screen. Use after OCR to interact with elements.

    Args:
        x: X position. If window is given, this is a fraction (0.0-1.0) of
           window width. Otherwise, screen pixels.
        y: Y position. If window is given, this is a fraction (0.0-1.0) of
           window height. Otherwise, screen pixels.
        window: Optional window name to click within. Coordinates become
                relative to the window.
    """
    from ..input.actions import activate_app, click

    loop = asyncio.get_event_loop()

    if window:
        w = await _resolve_window(window)
        if w is None:
            return f"No window found matching '{window}'"
        # Activate the app so click events reach its window
        await loop.run_in_executor(None, activate_app, w.owner_pid)
        await asyncio.sleep(0.05)
        wx, wy, ww, wh = w.bounds
        screen_x = wx + x * ww
        screen_y = wy + y * wh
    else:
        screen_x, screen_y = x, y

    await loop.run_in_executor(None, click, screen_x, screen_y)
    return f"Clicked at ({screen_x:.0f}, {screen_y:.0f})"


_BROWSER_NAMES = {"google chrome", "safari", "arc", "firefox", "brave browser", "microsoft edge", "chromium", "opera", "vivaldi"}

_PIXELS_PER_LINE = 80  # how many pixels one "scroll line" maps to for JS scrolling


def _is_browser(w) -> bool:
    return w.owner_name.lower() in _BROWSER_NAMES


def _content_center(w) -> tuple[float, float]:
    """Return scroll coordinates targeting the content area of a window.

    For browsers, offsets downward to clear the tab bar + address bar
    (~90pt on Chrome). For other apps, uses the true center.
    """
    wx, wy, ww, wh = w.bounds
    sx = wx + ww / 2
    if _is_browser(w):
        chrome_height = 90
        content_top = wy + chrome_height
        content_height = wh - chrome_height
        sy = content_top + content_height / 2
    else:
        sy = wy + wh / 2
    return sx, sy


def _scroll_no_activate(w, direction: str, amount: int) -> None:
    """Scroll a window via CGEvent WITHOUT activating it.

    CGEvent scroll events are delivered to the window under the mouse cursor,
    regardless of which app is frontmost. We just need to:
    1. Save current mouse position
    2. Move mouse to target window's content area
    3. Fire scroll events
    4. Restore mouse position

    No focus switch, no activation — the frontmost app stays frontmost.
    The only visible artifact is a brief mouse cursor jump.
    """
    from ..input.actions import get_mouse_position, move_mouse

    from Quartz.CoreGraphics import (
        CGEventCreateScrollWheelEvent,
        CGEventPost,
        kCGHIDEventTap,
        kCGScrollEventUnitLine,
    )

    delta_y_lines, delta_x_lines = 0, 0
    if direction == "down":
        delta_y_lines = -amount
    elif direction == "up":
        delta_y_lines = amount
    elif direction == "right":
        delta_x_lines = -amount
    elif direction == "left":
        delta_x_lines = amount

    sx, sy = _content_center(w)

    # Save mouse position, move to target, scroll, restore mouse
    orig_x, orig_y = get_mouse_position()
    move_mouse(sx, sy)
    time.sleep(0.02)  # let mouse settle

    # Fire scroll events — split into smaller chunks for reliability
    lines_per_event = 3
    remaining_y = abs(delta_y_lines)
    sign_y = -1 if delta_y_lines < 0 else 1
    remaining_x = abs(delta_x_lines)
    sign_x = -1 if delta_x_lines < 0 else 1

    while remaining_y > 0 or remaining_x > 0:
        chunk_y = min(remaining_y, lines_per_event) * sign_y if remaining_y > 0 else 0
        chunk_x = min(remaining_x, lines_per_event) * sign_x if remaining_x > 0 else 0
        event = CGEventCreateScrollWheelEvent(
            None, kCGScrollEventUnitLine, 2, int(chunk_y), int(chunk_x)
        )
        CGEventPost(kCGHIDEventTap, event)
        remaining_y -= min(remaining_y, lines_per_event)
        remaining_x -= min(remaining_x, lines_per_event)
        if remaining_y > 0 or remaining_x > 0:
            time.sleep(0.01)  # small gap between chunks

    time.sleep(0.02)  # let scroll register

    # Restore original mouse position
    move_mouse(orig_x, orig_y)


async def _do_scroll(loop, w, direction: str, amount: int) -> None:
    """Scroll a window WITHOUT stealing focus.

    Priority:
    1. JS injection via AppleScript (browsers, requires Chrome setting)
    2. CGEvent scroll at cursor position (works if window is visible)
    """
    # Method 1: JS injection for browsers — completely invisible
    if _is_browser(w):
        from ..input.actions import scroll_browser_js

        delta_y_lines = 0
        if direction == "down":
            delta_y_lines = -amount
        elif direction == "up":
            delta_y_lines = amount
        delta_x_lines = 0
        if direction == "right":
            delta_x_lines = -amount
        elif direction == "left":
            delta_x_lines = amount

        px_y = -delta_y_lines * _PIXELS_PER_LINE
        px_x = -delta_x_lines * _PIXELS_PER_LINE
        ok = await loop.run_in_executor(
            None, scroll_browser_js, w.owner_name, px_y, px_x
        )
        if ok:
            return

    # Method 2: CGEvent scroll — move mouse to window, scroll, restore mouse
    # No activation needed: CGEvent scroll targets window under cursor
    await loop.run_in_executor(None, _scroll_no_activate, w, direction, amount)


@mcp.tool()
async def lumen_scroll(
    direction: str = "down",
    amount: int = 3,
    window: str | None = None,
) -> str:
    """Scroll within a window or at the current mouse position.

    Args:
        direction: "up", "down", "left", or "right".
        amount: Number of scroll lines (1-10). Default 3.
        window: Optional window to scroll in (scrolls at window center).
    """
    from ..input.actions import scroll

    loop = asyncio.get_event_loop()
    amount = max(1, min(20, int(amount)))

    if window:
        w = await _resolve_window(window)
        if w is None:
            return f"No window found matching '{window}'"
        await _do_scroll(loop, w, direction, amount)
    else:
        # No window target — scroll at current mouse position
        delta_y, delta_x = 0, 0
        if direction == "down":
            delta_y = -amount
        elif direction == "up":
            delta_y = amount
        elif direction == "right":
            delta_x = -amount
        elif direction == "left":
            delta_x = amount
        await loop.run_in_executor(None, scroll, None, None, delta_y, delta_x)

    target = f" in {window}" if window else ""
    return f"Scrolled {direction} by {amount}{target}"


@mcp.tool()
async def lumen_scroll_and_read(
    window: str,
    direction: str = "down",
    amount: int = 3,
) -> str:
    """Scroll a window and immediately read the new content via OCR.

    Combines scroll + wait + OCR into one fast call (~400ms total).
    Use this instead of calling lumen_scroll then lumen_ocr_window separately.
    Returns the OCR text of the window after scrolling.

    Args:
        window: App name or window title substring (e.g. "Chrome", "Twitter").
        direction: "up", "down", "left", or "right".
        amount: Number of scroll lines (1-10). Default 3.
    """
    w = await _resolve_window(window)
    if w is None:
        return f"No window found matching '{window}'"

    loop = asyncio.get_event_loop()
    amount = max(1, min(20, int(amount)))

    await _do_scroll(loop, w, direction, amount)
    await asyncio.sleep(0.15)  # settle for content render

    result = await loop.run_in_executor(None, ocr_window, w, "fast")
    return f"Scrolled {direction} by {amount}.\n{ocr_result_to_text(result)}"


@mcp.tool()
async def watch_screen(
    duration: float = 10.0,
    window: str | None = None,
    ocr: bool = False,
) -> str:
    """Watch the screen for changes over a period of time. Use after performing
    an action (click, scroll) to wait for and detect the resulting UI change
    instead of taking repeated screenshots. Returns a summary of each change event.

    Args:
        duration: Seconds to watch (default 10, max 60).
        window: Optional window to watch by name. If omitted, watches focused app.
        ocr: If True, runs OCR on each change and reports what new text appeared.
             Much more useful than AX-level changes for web content.
    """
    from ..capture.diff import FrameDiffer
    from ..capture.frame import capture_hash_only
    from ..ocr.differ import diff_ocr

    loop = asyncio.get_event_loop()
    duration = min(float(duration), 60.0)
    deadline = time.perf_counter() + duration
    events: list[dict] = []

    if ocr and window:
        # OCR-based watching: capture window, OCR, diff
        w = await _resolve_window(window)
        if w is None:
            return f"No window found matching '{window}'"

        prev_result = await loop.run_in_executor(None, ocr_window, w, "fast")

        while time.perf_counter() < deadline:
            await asyncio.sleep(0.5)  # poll every 500ms
            curr_result = await loop.run_in_executor(None, ocr_window, w, "fast")
            diff = diff_ocr(prev_result, curr_result)

            if diff.added_text or diff.removed_text:
                event: dict = {
                    "timestamp": round(diff.timestamp, 3),
                    "summary": diff.summary,
                }
                if diff.added_text:
                    event["new_text"] = [r.text for r in diff.added_text[:20]]
                if diff.removed_text:
                    event["removed_text"] = [
                        r.text for r in diff.removed_text[:10]
                    ]
                events.append(event)

            prev_result = curr_result
    elif _state_bus is not None:
        # AX-based watching (original behavior)
        while time.perf_counter() < deadline:
            remaining = deadline - time.perf_counter()
            if remaining <= 0:
                break
            changeset = await _state_bus.wait_for_change(timeout=remaining)
            if changeset is None:
                break
            events.append(
                {
                    "timestamp": round(changeset.timestamp, 3),
                    "summary": changeset.summary,
                    "added": len(changeset.added),
                    "removed": len(changeset.removed),
                    "changed": len(changeset.changed),
                }
            )

    return json.dumps({"events": events, "watched_s": duration})
