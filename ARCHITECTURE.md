# Lumen Architecture

**A universal local perception daemon for AI agents.**

Version 0.2 — March 6, 2026

---

## What Lumen Is

Lumen is a local daemon that gives AI agents **eyes and ears** on the user's machine. It continuously converts screen state and audio into structured text, streamed to reasoning models via MCP. The core thesis: decouple *seeing* (cheap, fast, local) from *thinking* (expensive, rare, cloud).

This solves the "screenshot bottleneck" in AI computer use — instead of sending 10,000+ image tokens per screenshot, send ~50-100 text tokens per scene description.

### What Lumen Is NOT

Lumen is not an agent. It doesn't make decisions or take actions autonomously. It's pure perception — the sensory layer that agents consume. Any agent (Claude, GPT, Gemini, local models) can use Lumen's MCP tools to see and hear what's on the user's machine.

---

## Design Principles

1. **Perception is separate from action.** Perception (reading the screen, listening to audio) runs continuously in the background with zero interference. Action (clicking, typing, scrolling) requires explicit invocation and careful isolation.

2. **Cheap local processing, expensive cloud reasoning.** Local models do the heavy lifting of converting raw pixels/audio into structured text. The cloud reasoning model only receives text tokens.

3. **Platform-native over cross-platform.** macOS Accessibility APIs, Apple Vision OCR, CoreAudio, and CoreGraphics are all better than any cross-platform abstraction. Windows UI Automation is the secondary target.

4. **Layered perception with intelligent routing.** Not every app needs the same perception strategy. Browsers need OCR; native apps have rich accessibility trees; video needs frame sampling; audio needs transcription. Lumen routes to the cheapest effective method per app.

---

## Architecture Overview

```
┌──────────────────────────────────────────────────────────┐
│                     LUMEN DAEMON                         │
│                                                          │
│  PERCEPTION (always background, zero interference)       │
│  ┌────────────┐  ┌────────────┐  ┌──────────────────┐  │
│  │   SIGHT    │  │  HEARING   │  │    CONTEXT       │  │
│  │            │  │            │  │                  │  │
│  │ AX Tree    │  │ Audio Tap  │  │ Native MCP       │  │
│  │ OCR        │  │ STT Model  │  │ Connectors       │  │
│  │ Vision     │  │ (Moonshine)│  │ (Slack, Gmail..) │  │
│  └─────┬──────┘  └─────┬──────┘  └────────┬─────────┘  │
│        └───────────┬────┘─────────────────┘              │
│                    ▼                                     │
│          ┌─────────────────┐                             │
│          │  State Differ   │  (unified cross-channel)    │
│          └────────┬────────┘                             │
│                   ▼                                      │
│          ┌─────────────────┐                             │
│          │  MCP Transport  │  ← Tools + Event Stream     │
│          └────────┬────────┘                             │
│                   │                                      │
│  ACTION (explicit invocation, isolated per target)       │
│  ┌────────────┐  ┌────────────┐  ┌──────────────────┐  │
│  │ CDP        │  │ Headless   │  │ CGEvent          │  │
│  │ (browser)  │  │ Playwright │  │ (native apps)    │  │
│  └────────────┘  └────────────┘  └──────────────────┘  │
└──────────────────────────────────────────────────────────┘
                    │
                    ▼
           ┌────────────────┐
           │ Reasoning Model│  (Claude / GPT / local)
           │  "Slow Loop"   │
           └────────────────┘
```

---

## Channel 1: SIGHT (Screen Perception)

Three layers, fast to slow, routed per-app.

### Layer 1A: Accessibility Tree (AX)

**What:** macOS Accessibility API via pyobjc. Returns semantic UI elements — buttons, labels, text fields, their states and values.

**Latency:** ~5-50ms depending on tree depth.

**Strengths:** Zero model cost. Instant. Structured data (role, title, value, focused/enabled states). Works great for native macOS apps (Mail, Notes, Finder, System Preferences).

**Weaknesses:** Browsers expose only chrome (tabs, address bar, buttons) — zero web page content. Electron apps vary wildly. Menu bar noise can overwhelm output.

**When to use:** Primary for native apps. Secondary for browsers (tab titles, URL bar only).

### Layer 1B: OCR (Apple Vision Framework)

**What:** On-device text recognition via Apple's Vision framework. Returns text with bounding boxes, grouped by spatial columns.

**Latency:** ~100-250ms (accurate mode), ~50-100ms (fast mode).

**Strengths:** Reads text from anything visible — web content, videos, images, PDFs on screen. Column-aware spatial grouping ([CHROME], [NAV], [CONTENT], [SIDEBAR]). Free, no model needed.

**Weaknesses:** No semantic understanding — just raw text. Spatial grouping thresholds are currently hardcoded. Can't understand non-text visual content (images, charts, icons).

**When to use:** Primary for browsers and web content. Supplementary for native apps (charts, images, custom-rendered content).

### Layer 1C: Vision Model (Qwen 3.5 via Ollama)

**What:** Local multimodal model that takes a screenshot and returns a scene description.

**Latency:** ~200-800ms (4B model on M-series Mac), ~2-5s (9B model).

**Available models (March 2026):**

| Model | Size | OCRBench | VideoMME | MMMU-Pro | Notes |
|-------|------|----------|----------|----------|-------|
| Qwen 3.5-0.8B | 0.8B | 74.5 | — | — | 137 tok/s, runs on anything |
| Qwen 3.5-2B | 2B | 84.5 | 75.6 | — | Sweet spot for on-device |
| Qwen 3.5-4B | 4B | — | — | — | Current default |
| Qwen 3.5-9B | 9B | 87.7 | — | 70.1 | Beats GPT-oss-120B on visual reasoning |

**Strengths:** Understands spatial relationships, identifies UI state ("compose window open, cursor in subject line"), can describe non-text visual content.

**Weaknesses:** Slowest layer. Requires Ollama running. Early-fusion multimodal training in Qwen 3.5 significantly improves quality over older VLMs.

**When to use:** For spatial understanding, non-text visual content, or when AX+OCR can't capture the full picture. Use sparingly — it's the expensive layer.

### Perception Routing Strategy

| App Type | Primary | Secondary | Tertiary |
|----------|---------|-----------|----------|
| **Native macOS** (Mail, Finder, Notes) | AX tree | OCR (for images/charts) | Vision (rare) |
| **Browsers** (Chrome, Safari, Arc) | OCR | AX (chrome-level info only) | Vision (layout understanding) |
| **Electron apps** (Discord, Slack, VS Code) | OCR + AX hybrid | Vision | — |
| **Media players** (video, games) | Vision + OCR (subtitles) | — | — |
| **Terminal** | AX (if accessible) | OCR | — |

**Current state:** The orchestrator treats all apps identically (AX primary, vision supplementary). This needs to change to the per-app routing above.

---

## Channel 2: HEARING (Audio Perception)

### NOT YET IMPLEMENTED — Design Spec

Two layers: capture and transcription.

### Layer 2A: System Audio Capture

**What:** Tap audio from specific processes or system-wide.

**macOS options:**

| API | macOS Version | Capabilities | Python Path |
|-----|--------------|--------------|-------------|
| CoreAudio Tap API | 14.4+ | Per-process by PID | Fragile via pyobjc; prefer Swift helper |
| ScreenCaptureKit | 12.3+ | System audio, per-app | pyobjc bindings exist (known issues on 15) |
| Virtual audio device | Any | System-wide | BlackHole/Soundflower; requires user setup |

**Recommended approach:** A small Swift helper binary (~100 lines) that uses CoreAudio Tap API to capture audio from a target process and pipes raw PCM to stdout. Lumen's Python process reads the pipe. This avoids pyobjc fragility for low-level audio APIs while keeping the main codebase in Python.

### Layer 2B: Speech-to-Text

**What:** Convert audio stream to text in real-time.

**Available local models:**

| Model | Size | Latency | WER | Notes |
|-------|------|---------|-----|-------|
| Moonshine Tiny | 26MB | 107ms | 6.65% | Beats Whisper Large V3 accuracy. Purpose-built for streaming. |
| Moonshine Medium | 245MB | ~200ms | Better | Good streaming accuracy |
| MLX-Whisper | ~1.5GB | ~1s | — | Better for batch; uses Apple Neural Engine |
| whisper.cpp | ~1.5GB | ~1.2s | — | Direct Neural Engine access |

**Recommended:** Moonshine Tiny for real-time streaming (107ms latency, 26MB, better accuracy than Whisper Large V3). Moonshine is specifically designed for live audio streams without the 30-second padding that Whisper requires.

### Audio Output Format

```
[AUDIO] chrome: speech detected — "I built a bot to trade faster than any human"
[AUDIO:diff] chrome: "...used Deepgram Nova-3 to transcribe live speeches..."
[AUDIO] system: notification sound (Slack)
[AUDIO] zoom: speaker changed — new voice detected
```

---

## Channel 3: CONTEXT (Structured App State)

### Hybrid Routing

When a native MCP connector exists for an app (Slack MCP, Gmail MCP, Figma MCP, etc.), use it directly. The structured data from a native connector is always better than OCR/vision.

Lumen's perception layer handles everything else — the universal fallback for any app that doesn't have a dedicated connector.

**Current state:** `router/hybrid.py` exists but is essentially empty (~35 lines, unused). The routing logic needs to live in the orchestrator.

---

## Unified Output Format

All three channels merge into one structured text stream:

```
[SCREEN] chrome: x.com/home — tweet by @obscicron, video playing (0:18/1:30)
[SCREEN] chrome: trading dashboard visible, live prices updating
[AUDIO]  chrome: speech — "matched words with markets, instantly sweep all orders under 99 cents"
[SCREEN:diff] video progress 0:22/1:30, subtitle text changed
[AUDIO:diff]  chrome: speech — "exit at $1.00 for profit"
[AX]     chrome: 3 tabs open, "Home / X" active, URL bar: x.com/home
```

The reasoning model receives 50-100 text tokens per update instead of 10,000+ image tokens per screenshot.

---

## Action Isolation

This is the hardest unsolved problem. The user is actively using their machine while Lumen executes actions on their behalf. Actions (click, scroll, type) must not interfere with the user's own input.

### The Problem

On macOS, most input methods require the target app to be frontmost:
- CGEvent keyboard/scroll events go to the frontmost app or window under cursor
- App activation via NSRunningApplication steals focus visibly
- AppleScript keystroke injection via System Events also targets the frontmost app

When the user is typing in Claude/Cowork while Lumen scrolls Chrome, the keystrokes land in the wrong app.

### Isolation Strategies (by target type)

| Target | Method | Focus Switch? | Maturity |
|--------|--------|--------------|----------|
| **Browser (user's session)** | Chrome DevTools Protocol (CDP) | None | High — CDP is mature, Chrome already exposes debug port via extension |
| **Browser (isolated)** | Headless Playwright | None | High — fully invisible, separate process |
| **Native app (visible)** | CGEvent at cursor position | Mouse jump only | Medium — requires target window visible and not obscured |
| **Native app (isolated)** | CGVirtualDisplay | None | Low — undocumented API, requires entitlement |
| **Any app** | AppleScript JS injection | None | Low — Chrome requires "Allow JavaScript from Apple Events" enabled |

### Recommended Implementation

**For browser actions (90% of use cases):**

Use CDP (Chrome DevTools Protocol). Chrome already exposes a debug port when the Claude in Chrome extension connects. Lumen can connect to the same CDP endpoint and execute JavaScript, scroll, click, take screenshots — all via the protocol, with zero focus switching.

```python
# CDP scroll — completely invisible
await cdp_session.send("Runtime.evaluate", {
    "expression": "window.scrollBy(0, 500)"
})

# CDP screenshot — no window activation needed
result = await cdp_session.send("Page.captureScreenshot")
```

**For native app actions:**

Use `_scroll_no_activate` (CGEvent scroll at cursor position with mouse save/restore). This works when the target window is visible and not fully obscured by the Claude window. The only artifact is a brief mouse cursor jump.

**For heavy automation flows:**

Spin up a headless Playwright instance. Completely isolated — separate browser, separate process, no UI at all. Good for multi-step web workflows where you don't need the user's cookies/session.

---

## Current Codebase State (v0.1.0)

### Stats

- **2,879 lines** of Python across 30+ files
- **9% test coverage** (252 lines of tests)
- **8 MCP tools** exposed via FastMCP
- **Platform:** macOS only (pyobjc, CoreGraphics, AppKit)

### Module Map

```
src/lumen/
  config.py            32 lines   Env var settings (LumenConfig dataclass)
  main.py             127 lines   CLI: serve / capture / demo
  orchestrator.py     211 lines   4-layer pipeline coordinator
  types.py             90 lines   Data classes (FrameHash, AXNode, OCRResult)
  windows.py          174 lines   CoreGraphics window enumeration & capture

  capture/
    daemon.py          81 lines   Async 20-30fps capture loop (uses mss)
    diff.py            32 lines   Frame hash-based change detection
    frame.py           92 lines   CoreGraphics capture + PIL handling

  ax/
    reader.py         234 lines   AX tree walk via pyobjc
    serializer.py     105 lines   AX → compact text / JSON
    differ.py          72 lines   AX snapshot diffing

  vision/
    base.py            17 lines   Abstract VisionModel ABC
    haiku.py           75 lines   Claude Haiku via API (broken config ref)
    qwen.py            63 lines   Qwen 3.5 via Ollama Python client
    ollama.py          83 lines   Direct Ollama HTTP calls (redundant with qwen.py)

  ocr/
    engine.py         307 lines   Apple Vision framework OCR + column grouping
    differ.py          67 lines   OCR text change detection

  mcp_server/
    server.py         485 lines   FastMCP: 8 tools + scroll isolation logic

  input/
    actions.py        430 lines   CGEvent click/scroll/type + AppleScript helpers

  router/
    hybrid.py          35 lines   (Unused placeholder)

  action/
    __init__.py         0 lines   (Empty)
```

---

## Known Issues

### Critical

**C1 — Scroll steals focus or fails silently.** Multiple approaches attempted (CGEvent activation, AppleScript System Events keystrokes, AppleScript JS injection). CGEvent activation causes visible window flicker. System Events keystrokes land in the wrong app. JS injection requires Chrome's "Allow JavaScript from Apple Events" setting. Current fallback (`_scroll_no_activate`) moves cursor to target window and fires CGEvent scroll — works if target is visible, but cursor jump is visible. **Root fix: CDP for browsers.**

**C2 — Missing dependencies in pyproject.toml.** `anthropic`, `ollama`, `mss`, `python-dotenv`, and `uvicorn` are imported but not listed as dependencies. Breaks reproducible installs.

**C3 — haiku.py references nonexistent config field.** `config.anthropic_api_key` doesn't exist in `config.py`. Will crash at runtime if Haiku model is selected.

**C4 — No audio channel.** Lumen is vision-only. Cannot hear speech, notifications, video audio, or any other sound. This is the biggest capability gap.

### High

**H1 — AX tree useless for browsers.** Browsers don't expose web content via macOS Accessibility. `get_screen_state` returns only tabs/chrome — zero page content. Should auto-detect browsers and recommend OCR.

**H2 — AX menu bar noise.** `_SKIP_ROLES` filters `AXMenuBar` but not child `AXMenuItem` nodes. Result: hundreds of menu items in output. The user's fix (from dogfood session) partially addressed this but the fix depends on whether it was applied to reader.py.

**H3 — No browser-aware routing in orchestrator.** `orchestrator.py` treats all apps identically. Should route OCR-first for browsers, AX-first for native apps.

**H4 — Vision cooldown too long (5 seconds).** Hardcoded in orchestrator. For interactive browsing, need 1-2s. Should be configurable per-app.

**H5 — No streaming MCP.** Current architecture is request-response only. The thesis calls for subscription/event-stream transport (push updates to reasoning model without polling). Nobody has shipped this for MCP yet — would be a major differentiator.

### Medium

**M1 — OCR spatial thresholds hardcoded.** Column boundaries (8% chrome, 22% nav, 25% sidebar) are hardcoded in `ocr/engine.py`. Works for Twitter but breaks for single-column layouts.

**M2 — Dual capture systems.** `daemon.py` uses `mss` for screen capture. `frame.py` uses CoreGraphics. Should be unified.

**M3 — Vision model redundancy.** Three vision modules (`haiku.py`, `qwen.py`, `ollama.py`) with overlapping functionality. `ollama.py` and `qwen.py` both talk to Ollama via different methods.

**M4 — No error recovery.** Ollama connection failures are swallowed silently. Screen recording permission denial causes a crash. AX permission denial returns empty tree with no user warning.

**M5 — `_event_post_to_pid` is dead code.** Incomplete ctypes attempt in `actions.py`. Never called.

**M6 — `scroll_via_keys` sends keystrokes to wrong app.** System Events `tell process` doesn't actually route keystrokes to background apps — they go to the frontmost app. This function is actively harmful (sends Page Down to user's active window).

**M7 — AppleScript string injection fragile.** Building AppleScript commands with f-strings. Quotes or backslashes in user content will break the script.

### Low

**L1 — Test coverage is 9%.** Critical modules (windows.py, ocr/engine.py, orchestrator.py, input/actions.py) have zero tests.

**L2 — No logging framework.** Only `basicConfig` in main.py. No per-module loggers, no structured logging.

**L3 — No metrics/observability.** Can't measure latency, error rates, or throughput in production.

**L4 — Window scaling doesn't handle multi-monitor.** `_retina_scale()` is cached globally. Different monitors may have different scale factors.

---

## Implementation Roadmap

### Phase 1: Fix Action Isolation (Scroll Problem)

**Goal:** Lumen can scroll and interact with Chrome without interfering with the user.

1. **Add CDP client.** Connect to Chrome's debug port (already exposed by Claude in Chrome extension). Use `Runtime.evaluate` for scrolling, `DOM` methods for clicking, `Page.captureScreenshot` for visual capture. This replaces all the CGEvent/AppleScript scroll hacks.

2. **Remove broken scroll methods.** Delete `scroll_via_keys` (sends keys to wrong app), simplify `_do_scroll` to: CDP for browsers, CGEvent-at-cursor for everything else.

3. **Expose CDP as MCP tools.** `lumen_scroll`, `lumen_click` for browsers should route through CDP transparently.

### Phase 2: Add Audio Channel

**Goal:** Lumen can hear what's playing on the user's machine.

1. **Swift audio helper.** ~100 lines of Swift that uses CoreAudio Tap API (macOS 14.4+) to capture audio from a target process by PID. Pipes raw PCM (16kHz, mono, int16) to stdout. Lumen spawns it as a subprocess.

2. **Moonshine integration.** Feed audio chunks from the Swift helper into Moonshine Tiny (26MB, 107ms latency). Output structured transcript with timestamps.

3. **Audio MCP tools.** New tools: `lumen_listen(window)` — start transcribing audio from a specific app. `lumen_audio_state()` — current audio transcription buffer.

4. **State diffing for audio.** Only push new transcript segments, not the full buffer. Delta format: `[AUDIO:diff] "...new sentence fragment..."`.

### Phase 3: Intelligent Perception Routing

**Goal:** Lumen automatically uses the cheapest effective perception method per app.

1. **App classification.** Detect app type from bundle ID or process name. Route to appropriate perception strategy.

2. **Browser-first OCR.** For all browsers, use OCR as primary perception. AX only for chrome-level info (tabs, URL).

3. **Adaptive vision cooldown.** Reduce from 5s to 1-2s for interactive apps. Increase for static apps. Make configurable per-app.

4. **Hybrid router activation.** Wire up `router/hybrid.py` to check for native MCP connectors before falling back to vision.

### Phase 4: Streaming MCP Transport

**Goal:** Push perception updates to reasoning models without polling.

1. **SSE event stream.** In addition to request-response tools, add a `screen://` resource that pushes state diffs as Server-Sent Events.

2. **Subscription API.** `lumen_subscribe(window, channels=["screen", "audio"])` — start receiving push updates for a specific window.

3. **Unified diff format.** Merge screen/audio/AX diffs into one timestamped event stream.

### Phase 5: Production Hardening

1. **Fix pyproject.toml** — add all missing dependencies.
2. **Add structured logging** — per-module loggers, structured JSON output.
3. **Add error recovery** — retry Ollama, graceful degradation for permission failures.
4. **Test coverage to 60%+** — focus on windows.py, ocr/engine.py, mcp_server/server.py.
5. **Performance benchmarks** — automated latency/throughput measurement.

---

## Competitive Landscape (March 2026)

### Direct Competitors

| Project | Architecture | Key Difference from Lumen |
|---------|-------------|--------------------------|
| **JARVIS** (@Kajutek2006) | Ollama + Whisper + Kokoro, fully local | Ships full agent loop but no MCP — not composable |
| **OpenClaw** (247k GitHub stars) | Cloud-first, screenshots → GPT-4/Claude | No local models, no real-time perception, expensive |
| **DeskGenie** (@hemantvirmani) | Desktop agent, early stage | Unknown architecture |
| **UI-TARS** | Vision-language-action model | End-to-end model, not a perception layer |

### Lumen's Differentiators

1. **MCP-native.** Composable with any agent ecosystem. Nobody else has real-time perception via MCP.
2. **Local-first.** Qwen 3.5 + Apple Vision + Moonshine = full perception stack without cloud API calls.
3. **Structured text output.** 50-100 tokens per screen state vs. 10,000+ tokens per screenshot.
4. **Multi-channel.** Sight + hearing + AX + native connectors in one daemon.
5. **macOS-native.** Platform-specific APIs (CoreGraphics, AX, CoreAudio, Vision framework) over cross-platform abstractions.

### Key Signals from Twitter (March 2-6, 2026)

- Qwen 3.5-0.8B achieves 137 tok/s for OCR on RTX 3060 — validates small models for fast-loop perception
- dots.ocr (RedNote) and DeepSeek-OCR2 running locally via MLX — purpose-built OCR models may beat Apple Vision
- Microsoft pricing per-agent licenses for 365 — desktop agents are now a product category
- "Smaller models work better than expected for UI grounding" — 4B may be overkill for the fast loop

---

## Local Model Inventory

### Vision/OCR

| Model | Params | Best For | Inference |
|-------|--------|----------|-----------|
| Qwen 3.5-0.8B | 0.8B | Fast OCR, basic scene description | Ollama, MLX, llama.cpp |
| Qwen 3.5-2B | 2B | Balanced OCR + scene understanding | Ollama, MLX |
| Qwen 3.5-4B | 4B | Strong visual reasoning | Ollama, MLX |
| Qwen 3.5-9B | 9B | Best-in-class visual reasoning | Ollama, MLX |
| dots.ocr | Small | Purpose-built OCR | MLX-VLM |
| DeepSeek-OCR2 | Small | Fast OCR (less accurate than dots.ocr) | MLX-VLM |
| Apple Vision | N/A | On-device OCR (free, no model needed) | Native framework |

### Audio/Speech

| Model | Size | Latency | Best For |
|-------|------|---------|----------|
| Moonshine Tiny | 26MB | 107ms | Real-time streaming transcription |
| Moonshine Medium | 245MB | ~200ms | Higher accuracy streaming |
| MLX-Whisper | ~1.5GB | ~1s | Batch transcription |
| whisper.cpp | ~1.5GB | ~1.2s | Neural Engine acceleration |

### Platform APIs (Zero Model Cost)

| API | What It Provides | Latency |
|-----|-----------------|---------|
| macOS Accessibility (AX) | Semantic UI elements, states, values | ~5-50ms |
| Apple Vision OCR | Text extraction with bounding boxes | ~50-250ms |
| CoreAudio Tap | Per-process audio capture | ~0ms |
| CoreGraphics | Screen capture, window enumeration | ~10-30ms |
| ScreenCaptureKit | System audio + screen capture | ~0ms |

---

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `OLLAMA_HOST` | `http://localhost:11434` | Ollama server URL |
| `LUMEN_CAPTURE_FPS` | `20` | Capture loop frames per second |
| `LUMEN_DIFF_THRESHOLD` | `0.02` | Fraction of changed pixels to trigger vision |
| `LUMEN_VISION_MODEL` | `qwen3.5:4b` | Ollama model name for vision |
| `LUMEN_MCP_PORT` | `8765` | Port for MCP SSE server |

### Missing (Should Add)

| Variable | Suggested Default | Description |
|----------|------------------|-------------|
| `LUMEN_VISION_COOLDOWN` | `5.0` | Seconds between vision inference calls |
| `LUMEN_AX_COOLDOWN` | `0.1` | Seconds between AX tree reads |
| `LUMEN_OCR_LEVEL` | `fast` | OCR recognition level (fast/accurate) |
| `LUMEN_CHROME_CDP_PORT` | `9222` | Chrome DevTools Protocol debug port |
| `LUMEN_AUDIO_MODEL` | `moonshine-tiny` | Speech-to-text model |
| `LUMEN_LOG_LEVEL` | `INFO` | Logging verbosity |

---

## File History

| Document | Date | Content |
|----------|------|---------|
| `CLAUDE.md` | Initial | Project overview, commands, layout |
| `DOGFOOD-REPORT-2026-03-05.md` | Mar 5, 2026 | Bug reports, competitive intel, self-reflection |
| `ARCHITECTURE.md` | Mar 6, 2026 | This document — full architecture, issues, roadmap |
