"""Input actions via CoreGraphics events: click, scroll, type, keypress."""

from __future__ import annotations

import logging
import time

from AppKit import NSRunningApplication, NSApplicationActivateIgnoringOtherApps

logger = logging.getLogger(__name__)

from Quartz.CoreGraphics import (
    CGEventCreate,
    CGEventCreateKeyboardEvent,
    CGEventCreateMouseEvent,
    CGEventCreateScrollWheelEvent,
    CGEventGetLocation,
    CGEventPost,
    CGEventSetFlags,
    CGEventSetIntegerValueField,
    kCGEventFlagMaskAlternate,
    kCGEventFlagMaskCommand,
    kCGEventFlagMaskControl,
    kCGEventFlagMaskShift,
    kCGEventLeftMouseDown,
    kCGEventLeftMouseUp,
    kCGEventMouseMoved,
    kCGEventOtherMouseDown,
    kCGEventOtherMouseUp,
    kCGEventRightMouseDown,
    kCGEventRightMouseUp,
    kCGHIDEventTap,
    kCGMouseButtonCenter,
    kCGMouseButtonLeft,
    kCGMouseButtonRight,
    kCGMouseEventClickState,
    kCGScrollEventUnitLine,
)

# ── Virtual keycodes ───────────────────────────────────────────

_KEYCODES: dict[str, int] = {
    "return": 0x24,
    "enter": 0x24,
    "tab": 0x30,
    "space": 0x31,
    "delete": 0x33,
    "backspace": 0x33,
    "escape": 0x35,
    "esc": 0x35,
    "up": 0x7E,
    "down": 0x7D,
    "left": 0x7B,
    "right": 0x7C,
    "home": 0x73,
    "end": 0x77,
    "pageup": 0x74,
    "pagedown": 0x79,
    "f1": 0x7A,
    "f2": 0x78,
    "f3": 0x63,
    "f4": 0x76,
    "f5": 0x60,
    "f6": 0x61,
    "f7": 0x62,
    "f8": 0x64,
    "f9": 0x65,
    "f10": 0x6D,
    "f11": 0x67,
    "f12": 0x6F,
    "a": 0x00,
    "b": 0x0B,
    "c": 0x08,
    "d": 0x02,
    "e": 0x0E,
    "f": 0x03,
    "g": 0x05,
    "h": 0x04,
    "i": 0x22,
    "j": 0x26,
    "k": 0x28,
    "l": 0x25,
    "m": 0x2E,
    "n": 0x2D,
    "o": 0x1F,
    "p": 0x23,
    "q": 0x0C,
    "r": 0x0F,
    "s": 0x01,
    "t": 0x11,
    "u": 0x20,
    "v": 0x09,
    "w": 0x0D,
    "x": 0x07,
    "y": 0x10,
    "z": 0x06,
}

_MODIFIER_FLAGS: dict[str, int] = {
    "cmd": kCGEventFlagMaskCommand,
    "command": kCGEventFlagMaskCommand,
    "ctrl": kCGEventFlagMaskControl,
    "control": kCGEventFlagMaskControl,
    "alt": kCGEventFlagMaskAlternate,
    "option": kCGEventFlagMaskAlternate,
    "shift": kCGEventFlagMaskShift,
}


# ── Window activation ─────────────────────────────────────────


def activate_app(pid: int) -> bool:
    """Bring a window's owning app to the front by PID.

    Returns True if the activation succeeded.
    """
    app = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
    if app is None:
        return False
    return app.activateWithOptions_(NSApplicationActivateIgnoringOtherApps)


def activate_app_briefly(pid: int, restore_delay: float = 0.03) -> None:
    """Activate an app just long enough for events to reach it, then restore focus.

    Saves the current frontmost app, activates the target, waits briefly,
    then re-activates the original app. Used for scroll events that need
    the target app active but shouldn't permanently steal focus.
    """
    from AppKit import NSWorkspace

    workspace = NSWorkspace.sharedWorkspace()
    prev_app = workspace.frontmostApplication()

    target = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
    if target is None:
        return

    target.activateWithOptions_(NSApplicationActivateIgnoringOtherApps)
    time.sleep(restore_delay)

    # Restore the original foreground app
    if prev_app is not None and prev_app.processIdentifier() != pid:
        prev_app.activateWithOptions_(NSApplicationActivateIgnoringOtherApps)


# ── Mouse actions ──────────────────────────────────────────────


def get_mouse_position() -> tuple[float, float]:
    """Get current mouse position in screen points."""
    event = CGEventCreate(None)
    point = CGEventGetLocation(event)
    return (point.x, point.y)


def click(
    x: float,
    y: float,
    button: str = "left",
    click_count: int = 1,
) -> None:
    """Click at screen coordinates (in points).

    Args:
        x, y: Screen position in points (not pixels).
        button: "left", "right", or "middle".
        click_count: 1 for single click, 2 for double-click.
    """
    point = (x, y)

    if button == "right":
        down_type, up_type, btn = (
            kCGEventRightMouseDown,
            kCGEventRightMouseUp,
            kCGMouseButtonRight,
        )
    elif button == "middle":
        down_type, up_type, btn = (
            kCGEventOtherMouseDown,
            kCGEventOtherMouseUp,
            kCGMouseButtonCenter,
        )
    else:
        down_type, up_type, btn = (
            kCGEventLeftMouseDown,
            kCGEventLeftMouseUp,
            kCGMouseButtonLeft,
        )

    for i in range(click_count):
        down = CGEventCreateMouseEvent(None, down_type, point, btn)
        CGEventSetIntegerValueField(down, kCGMouseEventClickState, i + 1)
        CGEventPost(kCGHIDEventTap, down)

        time.sleep(0.05)

        up = CGEventCreateMouseEvent(None, up_type, point, btn)
        CGEventSetIntegerValueField(up, kCGMouseEventClickState, i + 1)
        CGEventPost(kCGHIDEventTap, up)

        if i < click_count - 1:
            time.sleep(0.05)


def move_mouse(x: float, y: float) -> None:
    """Move mouse to screen coordinates without clicking."""
    event = CGEventCreateMouseEvent(
        None, kCGEventMouseMoved, (x, y), kCGMouseButtonLeft
    )
    CGEventPost(kCGHIDEventTap, event)


def scroll(
    x: float | None = None,
    y: float | None = None,
    delta_y: int = -3,
    delta_x: int = 0,
) -> None:
    """Scroll at the given coordinates (or current mouse position).

    Args:
        x, y: Screen position in points. None = current mouse position.
        delta_y: Vertical scroll lines. Negative = scroll down, positive = up.
        delta_x: Horizontal scroll lines. Negative = right, positive = left.
    """
    if x is not None and y is not None:
        move_mouse(x, y)
        time.sleep(0.01)  # minimal settle — mouse move is near-instant

    event = CGEventCreateScrollWheelEvent(
        None, kCGScrollEventUnitLine, 2, delta_y, delta_x
    )
    CGEventPost(kCGHIDEventTap, event)


def scroll_browser_js(app_name: str, delta_y: int = 0, delta_x: int = 0) -> bool:
    """Scroll a browser window via JavaScript injection — no focus switch needed.

    Uses AppleScript to run window.scrollBy() inside the browser process.
    Works entirely in the background without activating the browser window.

    Args:
        app_name: Browser application name (e.g. "Google Chrome", "Safari").
        delta_y: Pixels to scroll vertically. Positive = down, negative = up.
        delta_x: Pixels to scroll horizontally. Positive = right, negative = left.

    Returns True if the scroll succeeded.
    """
    import subprocess

    # Lines per scroll → pixels (roughly 40px per line, matching browser default)
    js = f"window.scrollBy({int(delta_x)}, {int(delta_y)})"

    # Escape double quotes to prevent AppleScript injection
    safe_app = app_name.replace('\\', '\\\\').replace('"', '\\"')

    if app_name.lower() in ("safari",):
        script = f'''
            tell application "Safari"
                do JavaScript "{js}" in current tab of front window
            end tell
        '''
    else:
        script = f'''
            tell application "{safe_app}"
                tell front window's active tab
                    execute javascript "{js}"
                end tell
            end tell
        '''

    try:
        result = subprocess.run(
            ["osascript", "-e", script],
            capture_output=True, timeout=2,
        )
        if result.returncode == 0:
            return True
        err = result.stderr.decode().strip() if result.stderr else ""
        logger.debug("scroll_browser_js failed: %s", err)
        return False
    except Exception as e:
        logger.debug("scroll_browser_js exception: %s", e)
        return False


# ── Keyboard actions ───────────────────────────────────────────


def key_press(key: str, modifiers: list[str] | None = None) -> None:
    """Press a named key with optional modifiers.

    Args:
        key: Key name ("return", "escape", "tab", "a", "f1", etc.)
        modifiers: List of modifier names ("cmd", "ctrl", "alt", "shift").
    """
    key_lower = key.lower()
    keycode = _KEYCODES.get(key_lower)
    if keycode is None:
        raise ValueError(
            f"Unknown key: {key!r}. Known keys: {sorted(_KEYCODES.keys())}"
        )

    flags = 0
    for mod in modifiers or []:
        flag = _MODIFIER_FLAGS.get(mod.lower())
        if flag is None:
            raise ValueError(
                f"Unknown modifier: {mod!r}. Known: {sorted(_MODIFIER_FLAGS.keys())}"
            )
        flags |= flag

    # Key down
    down = CGEventCreateKeyboardEvent(None, keycode, True)
    if flags:
        CGEventSetFlags(down, flags)
    CGEventPost(kCGHIDEventTap, down)

    time.sleep(0.05)

    # Key up
    up = CGEventCreateKeyboardEvent(None, keycode, False)
    if flags:
        CGEventSetFlags(up, flags)
    CGEventPost(kCGHIDEventTap, up)


def type_text(text: str, interval: float = 0.02) -> None:
    """Type a string by synthesizing keyboard events.

    Uses CGEventKeyboardSetUnicodeString to handle arbitrary Unicode
    without needing a keycode lookup table for every character.
    """
    from Quartz.CoreGraphics import CGEventKeyboardSetUnicodeString

    for char in text:
        down = CGEventCreateKeyboardEvent(None, 0, True)
        CGEventKeyboardSetUnicodeString(down, len(char), char)
        CGEventPost(kCGHIDEventTap, down)

        up = CGEventCreateKeyboardEvent(None, 0, False)
        CGEventKeyboardSetUnicodeString(up, len(char), char)
        CGEventPost(kCGHIDEventTap, up)

        time.sleep(interval)
