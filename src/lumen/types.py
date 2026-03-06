from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class FrameHash:
    hash_hex: str
    timestamp: float
    width: int
    height: int


@dataclass(slots=True)
class AXNode:
    role: str
    title: str | None
    value: str | None
    description: str | None
    enabled: bool
    focused: bool
    selected: bool | None
    position: tuple[float, float] | None
    size: tuple[float, float] | None
    children: list[AXNode] = field(default_factory=list)


@dataclass(slots=True)
class AXSnapshot:
    app_name: str
    app_pid: int
    timestamp: float
    root: AXNode | None
    element_count: int


@dataclass(slots=True)
class ChangeSet:
    timestamp: float
    added: list[dict]
    removed: list[dict]
    changed: list[dict]
    summary: str


@dataclass(slots=True)
class WindowInfo:
    window_id: int
    owner_name: str  # "Google Chrome"
    owner_pid: int
    window_name: str  # "Twitter / X"
    bounds: tuple[float, float, float, float]  # x, y, w, h in points
    is_onscreen: bool
    layer: int


@dataclass(slots=True)
class OCRRegion:
    text: str
    confidence: float
    bbox: tuple[float, float, float, float]  # normalized 0-1, top-left origin
    bbox_pixels: tuple[int, int, int, int]  # absolute pixel coords


@dataclass(slots=True)
class OCRResult:
    timestamp: float
    window_owner: str
    window_name: str
    regions: list[OCRRegion]
    elapsed_ms: float


@dataclass(slots=True)
class OCRDiff:
    timestamp: float
    added_text: list[OCRRegion]
    removed_text: list[OCRRegion]
    stable_count: int
    summary: str


@dataclass(slots=True)
class ScreenState:
    timestamp: float
    ax_snapshot: AXSnapshot | None
    changeset: ChangeSet | None
    vision_description: str | None
    frame_hash: str
