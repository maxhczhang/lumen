"""Diff two AX snapshots into a compact ChangeSet."""

from __future__ import annotations

from collections import Counter

from ..types import AXNode, AXSnapshot, ChangeSet


def diff_snapshots(prev: AXSnapshot, curr: AXSnapshot) -> ChangeSet:
    """Produce a ChangeSet describing structural/value changes.

    Uses fingerprint set-difference: O(n) in element count.
    """
    prev_fps = _fingerprint_tree(prev.root) if prev.root else {}
    curr_fps = _fingerprint_tree(curr.root) if curr.root else {}

    prev_keys = set(prev_fps)
    curr_keys = set(curr_fps)

    added = [curr_fps[k] for k in curr_keys - prev_keys]
    removed = [prev_fps[k] for k in prev_keys - curr_keys]

    changed = []
    for k in prev_keys & curr_keys:
        if prev_fps[k] != curr_fps[k]:
            changed.append({"fingerprint": k, "old": prev_fps[k], "new": curr_fps[k]})

    parts: list[str] = []
    if curr.app_name != prev.app_name:
        parts.append(f"app switched: {prev.app_name} -> {curr.app_name}")
    if added:
        parts.append(f"+{len(added)} ({_top_roles(added)})")
    if removed:
        parts.append(f"-{len(removed)} ({_top_roles(removed)})")
    if changed:
        parts.append(f"~{len(changed)} changed")
    if not parts:
        parts.append("no change")

    return ChangeSet(
        timestamp=curr.timestamp,
        added=added,
        removed=removed,
        changed=changed,
        summary=" | ".join(parts),
    )


def _fingerprint_tree(node: AXNode | None) -> dict[str, dict]:
    if node is None:
        return {}
    result: dict[str, dict] = {}
    stack: list[tuple[AXNode, str]] = [(node, "")]
    while stack:
        n, prefix = stack.pop()
        key = f"{prefix}/{n.role}:{n.title or ''}:{n.value or ''}"
        result[key] = {
            "role": n.role,
            "title": n.title,
            "value": n.value,
            "focused": n.focused,
        }
        for i, child in enumerate(n.children):
            stack.append((child, f"{key}[{i}]"))
    return result


def _top_roles(nodes: list[dict], n: int = 3) -> str:
    counts = Counter(nd.get("role", "?") for nd in nodes)
    return ", ".join(f"{r}x{c}" for r, c in counts.most_common(n))
