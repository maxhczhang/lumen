# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

**Lumen** is a real-time MCP vision layer — a local application that continuously watches the screen and converts visual state into structured text streamed through MCP to reasoning models. The core insight: decouple *seeing* (cheap, fast, local) from *thinking* (expensive, rare, cloud).

This solves the "screenshot bottleneck" in AI computer use: instead of sending thousands of image tokens per screenshot, send ~50 text tokens per scene description.

## Architecture

The system has three layers:

### Layer 1: Streaming MCP Transport
MCP is currently request-response; this project adds subscription/event stream support. The MCP server continuously pushes structured text updates to the reasoning model without being polled. WebSockets or SSE for transport.

### Layer 2: Local Vision-to-Text Model
A lightweight multimodal model (LLaVA, PaliGemma, or similar) runs locally to convert screen frames into structured text like:
```
chrome browser open, gmail compose window, to field empty, cursor in subject line
```
Target: <100ms per frame on M-series Mac, processing at 5-10fps effective output rate. The training dataset (screenshot → structured description pairs) is the hard part, not the model architecture.

### Layer 3: State Diffing
Only diffs are pushed — full descriptions on keyframes, deltas on changes:
```
subject line now contains 'Q3 Report', cursor moved to body field
```

### Two-Loop Architecture
- **Fast loop (local):** Screen capture at 20-30fps → frame diffing → local vision model → structured text → MCP stream
- **Slow loop (cloud):** Reasoning model receives text stream → decides → issues action commands → action execution engine → native OS events

### Hybrid Routing
When a dedicated MCP connector exists (Figma, Gmail, Slack, etc.), route through it directly. The vision layer handles everything else as a universal fallback.

## Platform Target

**macOS first** — macOS Accessibility APIs provide rich structured data for free, reducing the work the vision model needs to do. Windows UI Automation is the secondary target.

## MVP Components to Build

1. **Screen capture daemon** — 20-30fps capture with frame diffing (only process changed frames)
2. **Local vision model** — Fine-tuned small multimodal model on screenshot → description pairs
3. **MCP streaming server** — Model-agnostic; works with Claude, GPT, Gemini, local models
4. **Action execution engine** — Translate model commands to native OS events (or macOS Accessibility API calls)
5. **Hybrid router** — Use native MCP connectors where available, vision layer as fallback

## Key Technical Decisions

- **5-10fps structured text output** is the target, not 30fps — enough temporal resolution without overloading the reasoning model
- **macOS Accessibility APIs** provide free structured data on top of which the vision model operates
- **Training data generation is the bottleneck** — collecting screenshot/description pairs across common apps in varied states
- **Latency target:** local vision model processes a frame in <100ms on consumer hardware

## Commands

```bash
# Install dependencies (first time)
uv sync

# Run the full system (MCP server + capture + vision)
uv run lumen serve

# Debug: print live structured descriptions to stdout
uv run lumen capture

# Demo: print structured text stream (no MCP)
uv run lumen demo

# Run tests
uv run pytest

# Lint
uv run ruff check .

# Standalone demo script (no install needed)
python scripts/demo.py
```

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| `OLLAMA_HOST` | `http://localhost:11434` | Ollama server URL |
| `LUMEN_CAPTURE_FPS` | `20` | Capture loop frames per second |
| `LUMEN_DIFF_THRESHOLD` | `0.02` | Fraction of changed pixels to trigger vision |
| `LUMEN_VISION_MODEL` | `qwen3.5:4b` | Ollama model name for vision (use `qwen3.5:9b` for higher quality) |
| `LUMEN_MCP_PORT` | `8765` | Port for MCP SSE server |

## Project Layout

```
src/lumen/
  config.py          # LumenConfig — env var settings
  main.py            # CLI: serve / capture / demo
  capture/
    daemon.py        # ScreenCaptureDaemon — async capture loop
    diff.py          # FrameDiffer — pixel-level change detection
  vision/
    base.py          # VisionModel ABC
    haiku.py         # HaikuVisionModel — Anthropic API stand-in
  mcp_server/
    server.py        # LumenMCPServer — tools + screen:// resource
  action/
    executor.py      # ActionExecutor — pynput mouse/keyboard
  router/
    hybrid.py        # HybridRouter — native connectors > vision fallback
```
