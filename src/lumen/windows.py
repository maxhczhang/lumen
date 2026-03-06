"""Window enumeration and targeting via CoreGraphics."""

from __future__ import annotations

import logging
import time

import objc

logger = logging.getLogger(__name__)
from Quartz.CoreGraphics import (
    CGRectMake,
    CGRectNull,
    CGWindowListCopyWindowInfo,
    CGWindowListCreateImage,
    CGImageGetWidth,
    CGImageGetHeight,
    kCGNullWindowID,
    kCGWindowImageDefault,
    kCGWindowImageBoundsIgnoreFraming,
    kCGWindowListOptionOnScreenOnly,
    kCGWindowListExcludeDesktopElements,
)

# Not exported by pyobjc, but stable since macOS 10.5
_kCGWindowListOptionIncludingWindow = 1 << 3

from .types import WindowInfo

# CGWindowInfo dictionary keys
_kOwnerName = "kCGWindowOwnerName"
_kOwnerPID = "kCGWindowOwnerPID"
_kWindowName = "kCGWindowName"
_kWindowNumber = "kCGWindowNumber"
_kBounds = "kCGWindowBounds"
_kLayer = "kCGWindowLayer"
_kOnScreen = "kCGWindowIsOnscreen"


def list_windows(onscreen_only: bool = True) -> list[WindowInfo]:
    """Enumerate all visible application windows.

    Returns windows sorted by z-order (front to back), filtered to
    layer 0 (normal app windows) to exclude menu bar, dock, etc.
    """
    opts = kCGWindowListOptionOnScreenOnly | kCGWindowListExcludeDesktopElements
    info_list = CGWindowListCopyWindowInfo(opts, kCGNullWindowID)
    if not info_list:
        return []

    windows: list[WindowInfo] = []
    for w in info_list:
        layer = int(w.get(_kLayer, -1))
        if layer != 0:
            continue

        bounds = w.get(_kBounds, {})
        windows.append(
            WindowInfo(
                window_id=int(w.get(_kWindowNumber, 0)),
                owner_name=str(w.get(_kOwnerName, "")),
                owner_pid=int(w.get(_kOwnerPID, 0)),
                window_name=str(w.get(_kWindowName, "") or ""),
                bounds=(
                    float(bounds.get("X", 0)),
                    float(bounds.get("Y", 0)),
                    float(bounds.get("Width", 0)),
                    float(bounds.get("Height", 0)),
                ),
                is_onscreen=bool(w.get(_kOnScreen, False)),
                layer=layer,
            )
        )

    return windows


def find_window(
    name: str | None = None,
    owner: str | None = None,
) -> WindowInfo | None:
    """Find the best window matching name/owner substring (case-insensitive).

    When matching by name, returns the first (frontmost) match.
    When matching by owner only, returns the largest window by area
    to avoid matching extension panels, popups, and toolbars.

    Args:
        name: Substring match against window title.
        owner: Substring match against owner app name.
    """
    matches = []
    for w in list_windows():
        if owner and owner.lower() not in w.owner_name.lower():
            continue
        if name and name.lower() not in w.window_name.lower():
            continue
        if name:
            return w  # name search → first (frontmost) match
        matches.append(w)

    if not matches:
        return None

    # Owner-only search → prefer largest window (skips extension panels, popups)
    return max(matches, key=lambda w: w.bounds[2] * w.bounds[3])


def capture_window_region(window: WindowInfo):
    """Capture ONLY the target window's pixels (no overlapping windows).

    Uses single-window capture via kCGWindowListOptionIncludingWindow,
    which requires Screen Recording permission. Falls back to rect-bounded
    capture if single-window returns None.

    Returns a CGImageRef. Caller must release it when done.
    """
    with objc.autorelease_pool():
        # Primary: single-window capture — isolates target, no contamination
        cg_image = CGWindowListCreateImage(
            CGRectNull,
            _kCGWindowListOptionIncludingWindow,
            window.window_id,
            kCGWindowImageBoundsIgnoreFraming,
        )
        if cg_image is not None:
            return cg_image

        # Fallback: rect-bounded capture (may include overlapping windows)
        x, y, w, h = window.bounds
        rect = CGRectMake(x, y, w, h)
        cg_image = CGWindowListCreateImage(
            rect,
            kCGWindowListOptionOnScreenOnly,
            kCGNullWindowID,
            kCGWindowImageDefault,
        )
        if cg_image is None:
            raise RuntimeError(
                f"Failed to capture window '{window.window_name}'"
            )
        return cg_image


def _retina_scale() -> float:
    """Detect Retina scale factor by comparing capture pixels to point bounds."""
    windows = list_windows()
    if not windows:
        return 2.0  # safe default for Retina Macs

    w = windows[0]
    _, _, pt_w, pt_h = w.bounds
    if pt_w < 10:
        return 2.0

    try:
        from Quartz.CoreGraphics import CGImageGetWidth

        cg_image = capture_window_region(w)
        px_w = CGImageGetWidth(cg_image)
        del cg_image
        return px_w / pt_w
    except Exception:
        return 2.0


# Cache the scale factor (doesn't change at runtime).
_scale: float | None = None


def get_retina_scale() -> float:
    """Get the cached Retina scale factor."""
    global _scale
    if _scale is None:
        _scale = _retina_scale()
    return _scale
