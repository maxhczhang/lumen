# Lumen: Feasibility Report

**Hardware:** Apple M4 · 16GB RAM · Metal 4
**Runtime:** Ollama 0.17.5 · Python 3.14
**Models tested:** Qwen 3.5 4B, Qwen 3.5 9B
**Date:** 2026-03-04

---

## Executive Summary

The brief's core target — **<100ms/frame structured text at 5-10fps** — is not
achievable with local vision models on this hardware. However, the benchmarks
reveal a viable **hybrid architecture** that can deliver useful results by
combining fast non-ML frame diffing with selective vision inference.

**Verdict: CONDITIONAL GO** — feasible with revised architecture.

---

## Raw Benchmark Data

### 1. Screen Capture

| Metric                 | Value     |
|------------------------|-----------|
| `screencapture` avg    | 33ms      |
| Effective capture FPS  | 31.7      |
| Theoretical max FPS    | 27.5      |

**Assessment:** Screen capture is NOT a bottleneck. 30fps+ is achievable.

### 2. Vision Model — Image Encoding (Prompt Eval)

This is the cost to "see" one frame — encoding the screenshot into the model's
context before any text is generated.

| Model        | Prompt Tokens | Time    | Throughput   | Max FPS  |
|--------------|---------------|---------|--------------|----------|
| Qwen 3.5 4B  | 2,069         | 170ms   | 5,258 tok/s  | ~5.8     |
| Qwen 3.5 9B  | 2,069         | 260ms   | 3,287 tok/s  | ~3.8     |

**Assessment:** Image encoding alone limits us to ~5.8fps (4B) or ~3.8fps (9B).
This is the hard ceiling even with zero-length output.

### 3. Vision Model — Text Generation

| Model        | Speed      | 16 tokens | 32 tokens | 64 tokens | 128 tokens |
|--------------|------------|-----------|-----------|-----------|------------|
| Qwen 3.5 4B  | 18.3 tok/s | 0.81s     | 1.68s     | 3.41s     | 6.92s      |
| Qwen 3.5 9B  | 12.8 tok/s | 1.20s     | 2.48s     | 5.02s     | 10.0s      |

**Assessment:** Generation is the dominant bottleneck. Even 16 tokens costs ~1s.

### 4. End-to-End Per-Frame Latency (4B, think=false)

| Task                         | Tokens | Total Time | Effective FPS |
|------------------------------|--------|------------|---------------|
| Change detect (YES/NO)       | 2      | 0.78s      | 1.29          |
| App name only                | 4      | 0.57s      | 1.76          |
| Compact 10-word summary      | 16     | 1.34s      | 0.75          |
| Compact 20-word description  | 32     | 2.56s      | 0.39          |
| Key-value structured output  | 48     | 3.20s      | 0.31          |
| Full description             | 392    | 22.35s     | 0.04          |

### 5. Accessibility API (macOS)

| Method              | Latency   | Notes                          |
|---------------------|-----------|--------------------------------|
| pyobjc AXUIElement  | 0.05ms    | Requires Accessibility perms   |
| AppleScript         | ~280ms    | Blocked without permissions    |

**Assessment:** AX API is 15,000x faster than vision for structured UI data.
Requires user-granted permissions but returns exact element trees, roles,
labels, and states with zero inference cost.

---

## Critical Finding: `think=false` is Mandatory

Qwen 3.5 uses chain-of-thought reasoning by default. Ollama's `RENDERER qwen3.5`
hides `<think>` tokens from the response, but they still consume the token budget.

| Mode           | 512 token budget | Visible output |
|----------------|------------------|----------------|
| think=default  | 512 tokens       | 0 chars        |
| think=default  | 1024 tokens      | 392 chars       |
| think=false    | 128 tokens       | 558 chars       |

Without `think=false`, the model spends **~630 tokens thinking** before
producing any visible output. This means:
- Default mode wastes ~34 seconds of generation on hidden reasoning
- `think=false` eliminates this entirely with no observable quality loss
  for structured output tasks

---

## Gap Analysis vs Brief Targets

| Brief Target                  | Measured Reality         | Gap       |
|-------------------------------|--------------------------|-----------|
| <100ms per frame              | 570ms minimum (4 tokens) | 5.7x      |
| 5-10fps structured text       | 0.3-1.3fps              | 4-33x     |
| Qwen 0.8B for fast loop       | Not available in Ollama  | Blocked   |
| Real-time continuous stream   | ~1 description/second    | Partial   |

---

## Revised Architecture Recommendation

The benchmarks suggest replacing the brief's "all-vision" approach with a
**hybrid perception pipeline**:

```
┌─────────────────────────────────────────────────────────────┐
│ LAYER 0: Frame Diff (no ML)                    ~1ms/frame   │
│ ├─ Pixel hash on 256×256 downscale                         │
│ ├─ Runs at 30fps continuously                              │
│ └─ Output: "changed" / "unchanged" boolean                 │
├─────────────────────────────────────────────────────────────┤
│ LAYER 1: Accessibility API                     ~0.05ms      │
│ ├─ Triggered on frame-diff change detection                │
│ ├─ Returns exact UI tree: elements, roles, labels, states  │
│ ├─ Zero inference cost, instant structured data            │
│ └─ Output: JSON element tree (the PRIMARY data source)     │
├─────────────────────────────────────────────────────────────┤
│ LAYER 2: Vision Model (Qwen 3.5 4B)           ~1-3s        │
│ ├─ Triggered selectively (new app, visual-only content)    │
│ ├─ Handles what AX can't: images, charts, canvas, video    │
│ ├─ think=false, 32-48 token budget                         │
│ └─ Output: compact visual description supplement           │
├─────────────────────────────────────────────────────────────┤
│ LAYER 3: Reasoning Model (cloud)              on-demand     │
│ ├─ Receives structured text from Layers 1+2 via MCP        │
│ ├─ Never sees raw pixels                                   │
│ └─ Output: decisions, actions, analysis                    │
└─────────────────────────────────────────────────────────────┘
```

### Why This Works

1. **AX API is the 80% solution.** Most UI state (buttons, text fields, labels,
   menus, selections, focus state) is perfectly captured by accessibility APIs
   at effectively zero cost. This is what screen readers use — it's battle-tested.

2. **Vision fills the gaps.** The 20% of screen content that AX can't capture
   (images, charts, custom canvas rendering, video content) gets selective
   vision inference at 0.3-1.3fps — acceptable for supplementary data.

3. **The MCP layer stays the same.** The brief's MCP streaming architecture is
   still valid — the data source just shifts from vision-primary to AX-primary.

4. **Cost profile improves dramatically.** The original plan called for
   continuous vision inference (~$0 local but high GPU utilization). The hybrid
   approach uses near-zero compute for 80%+ of frames.

---

## Risks and Mitigations

| Risk                                    | Mitigation                           |
|-----------------------------------------|--------------------------------------|
| AX permissions required                 | Prompt user at first launch          |
| AX coverage gaps (custom widgets)       | Fall back to vision for those areas  |
| Electron/web apps have variable AX      | Vision model as backup layer         |
| 16GB RAM limits concurrent model load   | Unload model when not actively used  |
| Qwen 3.5 0.8B/2B not in Ollama         | 4B works; smaller may arrive later   |

---

## Recommended Next Steps

1. **Scaffold the MCP server** — the transport layer is model-agnostic
2. **Build AX tree capture daemon** — the primary data source
3. **Add frame-diff change detector** — triggers AX refresh
4. **Integrate vision as Layer 2** — selective, not continuous
5. **Test with real apps** — validate AX coverage on common targets

---

## Hardware Scaling Notes

These benchmarks are on Apple M4 / 16GB. Expected scaling:

| Hardware              | 4B Prompt Eval | 4B Generation | Notes              |
|-----------------------|----------------|---------------|--------------------|
| M4 16GB (tested)      | 170ms          | 18.3 tok/s    | Current baseline   |
| M4 Pro 24GB (est.)    | ~120ms         | ~25 tok/s     | +40% GPU cores     |
| M4 Max 64GB (est.)    | ~70ms          | ~45 tok/s     | 2x GPU, can run 9B |
| M4 Ultra 128GB (est.) | ~35ms          | ~90 tok/s     | 4x GPU, run 32B    |

Even on M4 Ultra, continuous 10fps vision inference would require ~350ms/frame
(35ms encode + ~315ms for 28 tokens at 90 tok/s) = ~2.8fps with minimal output.
The hybrid AX approach remains superior on all hardware tiers.
