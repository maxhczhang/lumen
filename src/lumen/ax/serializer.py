"""Convert AX snapshots to LLM-readable text and JSON."""

from __future__ import annotations

from ..types import AXNode, AXSnapshot


def node_to_dict(node: AXNode, include_children: bool = True) -> dict:
    """Convert an AXNode tree to a JSON-serializable dict.

    Only includes non-default/non-empty fields to keep payloads small.
    """
    d: dict = {"role": node.role}
    if node.title:
        d["title"] = node.title
    if node.value:
        d["value"] = node.value
    if node.description:
        d["description"] = node.description
    if not node.enabled:
        d["enabled"] = False
    if node.focused:
        d["focused"] = True
    if node.selected is not None:
        d["selected"] = node.selected
    if node.position:
        d["pos"] = [round(node.position[0], 1), round(node.position[1], 1)]
    if node.size:
        d["size"] = [round(node.size[0], 1), round(node.size[1], 1)]
    if include_children and node.children:
        d["children"] = [node_to_dict(c) for c in node.children]
    return d


def snapshot_to_dict(snapshot: AXSnapshot) -> dict:
    return {
        "app": snapshot.app_name,
        "pid": snapshot.app_pid,
        "timestamp": snapshot.timestamp,
        "element_count": snapshot.element_count,
        "tree": node_to_dict(snapshot.root) if snapshot.root else None,
    }


def snapshot_to_compact_text(snapshot: AXSnapshot) -> str:
    """Produce a compact, LLM-readable text summary of the AX tree.

    Format example::

        App: Safari | Window: "AI Research - Google"
        [AXButton "Back" enabled] [AXButton "Forward" disabled]
        [AXTextField FOCUSED value="https://..."]
    """
    if snapshot.root is None:
        return f"App: {snapshot.app_name} (AX unavailable — grant Accessibility permission)"

    lines = [f"App: {snapshot.app_name} ({snapshot.element_count} elements)"]
    _flatten(snapshot.root, lines, depth=0)
    return "\n".join(lines)


# Structural roles that only matter if they have titled content.
_SKIP_UNTITLED = frozenset(
    {
        "AXGroup",
        "AXSplitGroup",
        "AXScrollArea",
        "AXLayoutArea",
        "AXLayoutItem",
        "AXUnknown",
    }
)


def _flatten(
    node: AXNode, lines: list[str], depth: int, max_depth: int = 8
) -> None:
    if depth > max_depth:
        return

    # Skip structural-only nodes with no useful labels.
    if node.role in _SKIP_UNTITLED and not node.title and not node.value:
        for child in node.children:
            _flatten(child, lines, depth, max_depth)
        return

    indent = "  " * depth
    parts = [node.role]
    if node.title:
        parts.append(f'"{node.title}"')
    if node.value:
        val = node.value[:80]
        parts.append(f'val="{val}"')
    if node.focused:
        parts.append("FOCUSED")
    if node.selected:
        parts.append("selected")
    if not node.enabled:
        parts.append("disabled")

    lines.append(f"{indent}[{' '.join(parts)}]")

    for child in node.children:
        _flatten(child, lines, depth + 1, max_depth)
