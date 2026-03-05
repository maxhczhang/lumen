"""Apple Vision framework OCR via pyobjc.

Uses VNRecognizeTextRequest for on-device text extraction with bounding boxes.
No pip dependency — Vision.framework is loaded at runtime via objc.loadBundle.
"""

from __future__ import annotations

import time

import objc
from Foundation import NSData
from Quartz.CoreGraphics import (
    CGImageGetHeight,
    CGImageGetWidth,
    CGImageCreateWithImageInRect,
    CGRectMake,
)

from ..types import OCRRegion, OCRResult, WindowInfo
from ..windows import capture_window_region


def _cgimage_to_nsdata(cgimage) -> NSData:
    """Convert a CGImageRef to PNG NSData for Vision compatibility.

    CGWindowListCreateImage returns CGImages with a pixel format that
    VNImageRequestHandler.initWithCGImage_options_ silently fails on.
    Converting to PNG data first works reliably.
    """
    from Quartz import (
        CGImageDestinationCreateWithData,
        CGImageDestinationAddImage,
        CGImageDestinationFinalize,
    )
    from Foundation import NSMutableData
    from CoreFoundation import kCFAllocatorDefault

    # Use TIFF (faster than PNG, no compression overhead)
    mdata = NSMutableData.alloc().init()
    dest = CGImageDestinationCreateWithData(mdata, "public.tiff", 1, None)
    CGImageDestinationAddImage(dest, cgimage, None)
    CGImageDestinationFinalize(dest)
    return mdata

# ── Vision framework lazy loading ──────────────────────────────

_VNRecognizeTextRequest = None
_VNImageRequestHandler = None
_VN_ACCURATE = None
_VN_FAST = None
_loaded = False


def _load_vision() -> None:
    """Load Vision.framework once at first use."""
    global _VNRecognizeTextRequest, _VNImageRequestHandler
    global _VN_ACCURATE, _VN_FAST, _loaded
    if _loaded:
        return

    bundle = objc.loadBundle(
        "Vision",
        bundle_path="/System/Library/Frameworks/Vision.framework",
        module_globals=globals(),
    )
    _VNRecognizeTextRequest = objc.lookUpClass("VNRecognizeTextRequest")
    _VNImageRequestHandler = objc.lookUpClass("VNImageRequestHandler")

    # Recognition levels: 0 = accurate, 1 = fast
    _VN_ACCURATE = 0
    _VN_FAST = 1
    _loaded = True


# ── Core OCR ───────────────────────────────────────────────────


def ocr_cgimage(
    cgimage,
    recognition_level: str = "accurate",
    languages: list[str] | None = None,
) -> list[OCRRegion]:
    """Run OCR on a CGImageRef.

    Args:
        cgimage: A CoreGraphics image reference.
        recognition_level: "accurate" (~100-250ms) or "fast" (~50ms).
        languages: Language hints, e.g. ["en"]. None = auto-detect.

    Returns list of OCRRegion with text, confidence, and bounding boxes.
    Vision uses bottom-left origin with normalized coords — we convert
    to top-left origin before returning.
    """
    _load_vision()

    img_w = CGImageGetWidth(cgimage)
    img_h = CGImageGetHeight(cgimage)

    request = _VNRecognizeTextRequest.alloc().init()
    level = _VN_FAST if recognition_level == "fast" else _VN_ACCURATE
    request.setRecognitionLevel_(level)
    if languages:
        request.setRecognitionLanguages_(languages)

    # Convert CGImage to data — initWithCGImage_options_ silently produces
    # zero results with CGImages from CGWindowListCreateImage.
    ns_data = _cgimage_to_nsdata(cgimage)
    handler = _VNImageRequestHandler.alloc().initWithData_options_(
        ns_data, None
    )
    result = handler.performRequests_error_([request], None)
    # pyobjc may return (bool, error) tuple or just bool
    success = result[0] if isinstance(result, tuple) else result
    if not success:
        return []

    regions: list[OCRRegion] = []
    observations = request.results()
    if not observations:
        return regions

    for obs in observations:
        candidates = obs.topCandidates_(1)
        if not candidates:
            continue

        text = candidates[0].string()
        confidence = float(candidates[0].confidence())

        # Vision bbox: bottom-left origin, normalized 0-1
        bb = obs.boundingBox()
        vx, vy, vw, vh = bb.origin.x, bb.origin.y, bb.size.width, bb.size.height

        # Convert to top-left origin (normalized)
        nx = vx
        ny = 1.0 - vy - vh
        nw = vw
        nh = vh

        # Pixel coordinates
        px = int(nx * img_w)
        py = int(ny * img_h)
        pw = int(nw * img_w)
        ph = int(nh * img_h)

        regions.append(
            OCRRegion(
                text=text,
                confidence=confidence,
                bbox=(nx, ny, nw, nh),
                bbox_pixels=(px, py, pw, ph),
            )
        )

    # Sort top-to-bottom, left-to-right
    regions.sort(key=lambda r: (r.bbox[1], r.bbox[0]))
    return regions


def ocr_window(
    window: WindowInfo,
    recognition_level: str = "accurate",
) -> OCRResult:
    """Capture a window region and OCR it.

    Captures the screen rect, runs OCR, and immediately releases the image.
    """
    t0 = time.perf_counter()

    with objc.autorelease_pool():
        cgimage = capture_window_region(window)
        try:
            regions = ocr_cgimage(cgimage, recognition_level)
        finally:
            del cgimage

    elapsed = (time.perf_counter() - t0) * 1000

    return OCRResult(
        timestamp=time.perf_counter(),
        window_owner=window.owner_name,
        window_name=window.window_name,
        regions=regions,
        elapsed_ms=round(elapsed, 1),
    )


def ocr_region(
    window: WindowInfo,
    x: float,
    y: float,
    width: float,
    height: float,
    recognition_level: str = "accurate",
) -> OCRResult:
    """OCR a sub-region of a window.

    Args:
        window: Target window.
        x, y: Top-left corner as fraction of window (0.0-1.0).
        width, height: Region size as fraction of window (0.0-1.0).
        recognition_level: "accurate" or "fast".

    Crops the CGImage before OCR to reduce processing time.
    """
    t0 = time.perf_counter()

    with objc.autorelease_pool():
        cgimage = capture_window_region(window)
        try:
            img_w = CGImageGetWidth(cgimage)
            img_h = CGImageGetHeight(cgimage)

            # Crop to the requested region
            crop_rect = CGRectMake(
                x * img_w, y * img_h, width * img_w, height * img_h
            )
            cropped = CGImageCreateWithImageInRect(cgimage, crop_rect)
            del cgimage

            regions = ocr_cgimage(cropped, recognition_level)
            del cropped
        except Exception:
            del cgimage
            raise

    elapsed = (time.perf_counter() - t0) * 1000

    return OCRResult(
        timestamp=time.perf_counter(),
        window_owner=window.owner_name,
        window_name=window.window_name,
        regions=regions,
        elapsed_ms=round(elapsed, 1),
    )


def find_text(
    window: WindowInfo,
    query: str,
    recognition_level: str = "accurate",
) -> list[OCRRegion]:
    """Find text matching a query within a window.

    Case-insensitive substring match. Returns matching OCR regions
    with their bounding boxes, useful for locating UI elements by
    visible text (inspired by Scrapling's find_by_text).
    """
    result = ocr_window(window, recognition_level)
    query_lower = query.lower()
    return [r for r in result.regions if query_lower in r.text.lower()]


def ocr_result_to_text(result: OCRResult, structured: bool = True) -> str:
    """Format an OCR result as compact, LLM-readable text.

    When structured=True, groups text by spatial region (nav, content, sidebar,
    chrome) based on x-coordinate position within the window. This makes the
    output much more useful for reasoning about page layout.
    """
    if not result.regions:
        return f"Window: {result.window_owner} — {result.window_name}\n(no text detected)"

    header = (
        f"Window: {result.window_owner} — {result.window_name} "
        f"({len(result.regions)} text regions, {result.elapsed_ms:.0f}ms)"
    )

    if not structured:
        return header + "\n" + "\n".join(r.text for r in result.regions)

    # Spatial region assignment using x-coordinate bands.
    # These thresholds work for most web layouts (Twitter, Reddit, etc.)
    # and degrade gracefully for single-column apps.
    chrome: list[str] = []     # top 8% — browser tabs, URL bar
    nav: list[str] = []        # leftmost 22% — sidebar navigation
    content: list[str] = []    # center — primary content / feed
    sidebar: list[str] = []    # rightmost 25% — trending, widgets

    for r in result.regions:
        nx, ny, nw, nh = r.bbox
        x_center = nx + nw / 2

        if ny < 0.08:
            chrome.append(r.text)
        elif x_center < 0.22:
            nav.append(r.text)
        elif x_center > 0.68:
            sidebar.append(r.text)
        else:
            content.append(r.text)

    lines = [header]
    if chrome:
        lines.append(f"[CHROME] {' | '.join(chrome)}")
    if nav:
        lines.append(f"[NAV] {' | '.join(nav)}")
    if content:
        lines.append("[CONTENT]")
        lines.extend(content)
    if sidebar:
        lines.append("[SIDEBAR]")
        lines.extend(sidebar)

    return "\n".join(lines)
