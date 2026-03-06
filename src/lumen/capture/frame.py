"""Screen capture via CoreGraphics + perceptual hash for change detection."""

from __future__ import annotations

import hashlib
import time

import objc
import Quartz.CoreGraphics as CG
from PIL import Image

from ..types import FrameHash

# Downscale target for change-detection hash.
_HASH_SIZE = 256


def capture_hash_only() -> FrameHash:
    """Lightweight capture: returns only a FrameHash for change detection.

    Uses PIL to downscale the raw CG pixel buffer to 256x256 before hashing,
    giving the same coarse change-detection behaviour as the original code.

    CRITICAL: raw_data (an __NSCFData / CFDataRef) is passed directly to
    Image.frombuffer — never converted via ``bytes()``.  The ``bytes()`` path
    triggers macOS-malloc RSS inflation because freed pages are kept in the
    allocator's magazine cache and never returned to the OS.
    """
    with objc.autorelease_pool():
        img_ref = CG.CGWindowListCreateImage(
            CG.CGRectInfinite,
            CG.kCGWindowListOptionOnScreenOnly,
            CG.kCGNullWindowID,
            CG.kCGWindowImageDefault,
        )
        if img_ref is None:
            raise RuntimeError("CGWindowListCreateImage returned None (no display?)")

        w = CG.CGImageGetWidth(img_ref)
        h = CG.CGImageGetHeight(img_ref)
        ts = time.perf_counter()

        provider = CG.CGImageGetDataProvider(img_ref)
        raw_data = CG.CGDataProviderCopyData(provider)
        del provider, img_ref  # release CG objects immediately

        # Build a PIL Image directly from the NSCFData buffer (zero-copy),
        # downscale to 256x256, and hash.  The full-res image is never
        # internalised — PIL reads from the CFData buffer on demand.
        img = Image.frombuffer("RGBA", (w, h), raw_data, "raw", "BGRA", 0, 1)
        small = img.resize((_HASH_SIZE, _HASH_SIZE), Image.NEAREST)
        hash_hex = hashlib.md5(small.tobytes()).hexdigest()
        del small, img, raw_data

        return FrameHash(hash_hex=hash_hex, timestamp=ts, width=w, height=h)


def capture_frame() -> tuple[FrameHash, Image.Image]:
    """Full capture: returns (FrameHash, PIL Image in RGBA).

    Only call this when the full image is actually needed (e.g. for vision).
    PIL is told to internalise the pixel data (via ``.load()``) so the
    CFDataRef can be released before the function returns.
    """
    with objc.autorelease_pool():
        img_ref = CG.CGWindowListCreateImage(
            CG.CGRectInfinite,
            CG.kCGWindowListOptionOnScreenOnly,
            CG.kCGNullWindowID,
            CG.kCGWindowImageDefault,
        )
        if img_ref is None:
            raise RuntimeError("CGWindowListCreateImage returned None (no display?)")

        w = CG.CGImageGetWidth(img_ref)
        h = CG.CGImageGetHeight(img_ref)
        ts = time.perf_counter()

        provider = CG.CGImageGetDataProvider(img_ref)
        raw_data = CG.CGDataProviderCopyData(provider)
        del provider, img_ref

        img = Image.frombuffer("RGBA", (w, h), raw_data, "raw", "BGRA", 0, 1)
        img.load()  # force PIL to copy pixels into its own storage
        del raw_data

        small = img.resize((_HASH_SIZE, _HASH_SIZE), Image.NEAREST)
        hash_hex = hashlib.md5(small.tobytes()).hexdigest()
        del small

        return FrameHash(hash_hex=hash_hex, timestamp=ts, width=w, height=h), img
