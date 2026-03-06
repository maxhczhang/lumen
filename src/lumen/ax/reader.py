"""macOS Accessibility tree reader via pyobjc."""

from __future__ import annotations

import re
import time

import AppKit
import ApplicationServices as AS
import objc

from ..types import AXNode, AXSnapshot

# Fetched in a single IPC round-trip per node.
_BATCH_ATTRS = [
    "AXRole",
    "AXTitle",
    "AXValue",
    "AXDescription",
    "AXEnabled",
    "AXFocused",
    "AXSelected",
    "AXPosition",
    "AXSize",
    "AXChildren",
]

# Roles whose children are never walked (leaf nodes or handled specially).
_LEAF_ROLES = frozenset(
    {
        "AXStaticText",
        "AXImage",
        "AXValueIndicator",
        "AXBusyIndicator",
        "AXProgressIndicator",
        "AXColorWell",
    }
)

# Roles skipped entirely — static OS chrome that wastes tokens.
_SKIP_ROLES = frozenset(
    {
        "AXMenuBar",
    }
)

_POINT_RE = re.compile(r"x[=:]([0-9.]+).*?y[=:]([0-9.]+)")
_SIZE_RE = re.compile(r"w(?:idth)?[=:]([0-9.]+).*?h(?:eight)?[=:]([0-9.]+)")

_permissions_prompted = False


def _parse_point(raw: object) -> tuple[float, float] | None:
    if raw is None:
        return None
    m = _POINT_RE.search(str(raw))
    return (float(m.group(1)), float(m.group(2))) if m else None


def _parse_size(raw: object) -> tuple[float, float] | None:
    if raw is None:
        return None
    m = _SIZE_RE.search(str(raw))
    return (float(m.group(1)), float(m.group(2))) if m else None


def _safe_str(v: object) -> str | None:
    if v is None:
        return None
    try:
        s = str(v)
        # Filter out AXValue error objects and null markers
        if not s or s == "<null>" or s.startswith("<AXValue "):
            return None
        return s
    except Exception:
        return None


def _safe_bool(v: object) -> bool:
    try:
        return bool(v)
    except Exception:
        return False


def _ensure_permissions() -> bool:
    """Check AX trust, auto-prompt on first call."""
    global _permissions_prompted
    if AS.AXIsProcessTrusted():
        return True
    if not _permissions_prompted:
        _permissions_prompted = True
        try:
            AS.AXIsProcessTrustedWithOptions(
                {AS.kAXTrustedCheckOptionPrompt: True}
            )
        except Exception:
            pass
    return AS.AXIsProcessTrusted()


def _build_node(element: object, depth: int, max_depth: int) -> AXNode | None:
    """Read one AX element with batched attribute fetch, recurse children."""
    err, values = AS.AXUIElementCopyMultipleAttributeValues(
        element, _BATCH_ATTRS, 0, None
    )
    if err != 0 or values is None:
        return None

    attrs = dict(zip(_BATCH_ATTRS, values))

    role = _safe_str(attrs.get("AXRole")) or "AXUnknown"

    # Skip menu bar and other static OS chrome — never useful for understanding
    # on-screen content and typically adds 300-400 nodes of pure noise.
    if role in _SKIP_ROLES:
        return None

    node = AXNode(
        role=role,
        title=_safe_str(attrs.get("AXTitle")),
        value=_safe_str(attrs.get("AXValue")),
        description=_safe_str(attrs.get("AXDescription")),
        enabled=_safe_bool(attrs.get("AXEnabled")),
        focused=_safe_bool(attrs.get("AXFocused")),
        selected=(
            _safe_bool(attrs.get("AXSelected"))
            if attrs.get("AXSelected") is not None
            else None
        ),
        position=_parse_point(attrs.get("AXPosition")),
        size=_parse_size(attrs.get("AXSize")),
        children=[],
    )

    if depth < max_depth and role not in _LEAF_ROLES:
        raw_children = attrs.get("AXChildren")
        if raw_children:
            try:
                for child in raw_children:
                    child_node = _build_node(child, depth + 1, max_depth)
                    if child_node is not None:
                        node.children.append(child_node)
            except Exception:
                pass  # children may become stale mid-walk

    return node


def _count_nodes(node: AXNode) -> int:
    count = 0
    stack = [node]
    while stack:
        n = stack.pop()
        count += 1
        stack.extend(n.children)
    return count


def read_app_by_pid(pid: int, max_depth: int = 6) -> AXSnapshot:
    """Walk the AX tree of any app by PID.

    Args:
        pid: Process identifier of the target app.
        max_depth: Tree depth limit.
    """
    with objc.autorelease_pool():
        running_app = AppKit.NSRunningApplication.runningApplicationWithProcessIdentifier_(
            pid
        )
        app_name = str(running_app.localizedName()) if running_app else "Unknown"
        ts = time.perf_counter()

        if not _ensure_permissions():
            return AXSnapshot(
                app_name=app_name,
                app_pid=pid,
                timestamp=ts,
                root=None,
                element_count=0,
            )

        ax_app = AS.AXUIElementCreateApplication(pid)
        root = _build_node(ax_app, depth=0, max_depth=max_depth)
        count = _count_nodes(root) if root else 0

        return AXSnapshot(
            app_name=app_name,
            app_pid=pid,
            timestamp=ts,
            root=root,
            element_count=count,
        )


def read_frontmost_app(max_depth: int = 6) -> AXSnapshot:
    """Walk the frontmost app's AX tree.

    Args:
        max_depth: Tree depth limit. Use 4 for browsers/Electron, 6 for native.
    """
    # autorelease_pool ensures ObjC temporaries created during the AX walk
    # (NSStrings, NSArrays, AXUIElementRefs) are released when the pool
    # drains — critical when this runs in a ThreadPoolExecutor thread that
    # lacks the main thread's automatic pool.
    with objc.autorelease_pool():
        ws = AppKit.NSWorkspace.sharedWorkspace()
        app = ws.frontmostApplication()
        pid = int(app.processIdentifier())
        app_name = str(app.localizedName() or "Unknown")
        ts = time.perf_counter()

        if not _ensure_permissions():
            return AXSnapshot(
                app_name=app_name,
                app_pid=pid,
                timestamp=ts,
                root=None,
                element_count=0,
            )

        ax_app = AS.AXUIElementCreateApplication(pid)
        root = _build_node(ax_app, depth=0, max_depth=max_depth)
        count = _count_nodes(root) if root else 0

        return AXSnapshot(
            app_name=app_name,
            app_pid=pid,
            timestamp=ts,
            root=root,
            element_count=count,
        )
