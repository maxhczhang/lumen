"""OCR diff: detect what text appeared or disappeared between two scans."""

from __future__ import annotations

import time

from ..types import OCRDiff, OCRRegion, OCRResult


def _fingerprint(region: OCRRegion, tolerance: float) -> str:
    """Create a spatial fingerprint for fuzzy matching.

    Buckets the y-coordinate to handle OCR non-determinism (slight
    bbox jitter between scans). Two regions match if they have the
    same text and fall in the same vertical band.
    """
    y_bucket = int(region.bbox[1] / tolerance) if tolerance > 0 else 0
    return f"{region.text}@{y_bucket}"


def diff_ocr(
    prev: OCRResult,
    curr: OCRResult,
    tolerance: float = 0.05,
) -> OCRDiff:
    """Compare two OCR results and return what changed.

    Args:
        prev: Previous OCR scan.
        curr: Current OCR scan.
        tolerance: Vertical bucketing tolerance (fraction of image height).
                   Regions within the same bucket are considered the same
                   position despite minor OCR jitter.

    Returns OCRDiff with added/removed text regions and a summary.
    """
    prev_fps = {_fingerprint(r, tolerance): r for r in prev.regions}
    curr_fps = {_fingerprint(r, tolerance): r for r in curr.regions}

    prev_keys = set(prev_fps.keys())
    curr_keys = set(curr_fps.keys())

    added = [curr_fps[k] for k in curr_keys - prev_keys]
    removed = [prev_fps[k] for k in prev_keys - curr_keys]
    stable = len(prev_keys & curr_keys)

    # Sort by position
    added.sort(key=lambda r: (r.bbox[1], r.bbox[0]))
    removed.sort(key=lambda r: (r.bbox[1], r.bbox[0]))

    parts: list[str] = []
    if added:
        parts.append(f"+{len(added)} new text regions")
    if removed:
        parts.append(f"-{len(removed)} removed")
    if not parts:
        parts.append("no text changes")
    summary = ", ".join(parts)

    return OCRDiff(
        timestamp=time.perf_counter(),
        added_text=added,
        removed_text=removed,
        stable_count=stable,
        summary=summary,
    )
