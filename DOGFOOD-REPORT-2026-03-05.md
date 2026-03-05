# Lumen Dogfood & Competitive Intelligence Report
**Date:** March 5, 2026
**Method:** Used Lumen's own MCP tools (as consumed by Cowork) while browsing Twitter for competitive signals

---

## Part 1: Dogfooding Observations (Bugs & Improvements)

### BUG: OCR Reads Wrong Window
**Severity: Critical**

When calling `lumen_ocr_window(window="Chrome")`, Lumen consistently reads the **Claude Options extension panel** instead of the active browser tab (Twitter). Both calls returned content from `chrome-extension://fcoeoabgfenejglbffodgkkbkcdhcgfn/options.html` — the Claude in Chrome settings page.

The window resolver matches "Chrome" to what appears to be a floating extension panel rather than the main browser window with the active tab content. This means OCR is functionally broken for Chrome browsing workflows.

**Fix:** Window resolution needs to prefer the main/largest Chrome window, or the one marked as focused/active, not extension popup windows. Consider filtering by window layer, size, or the `kCGWindowIsOnscreen` flag more aggressively.

**Claude Code prompt:**
```
In src/lumen/windows.py, the window resolution logic matches "Chrome" to an extension options panel instead of the main browser window. When multiple Chrome windows match (including extension popups, devtools, etc.), the resolver should prefer:
1. The largest visible window (by area)
2. Windows on layer 0
3. Windows whose title does NOT contain "chrome-extension://"
Fix the resolve logic so that `lumen_ocr_window(window="Chrome")` targets the main browser content window, not extension panels. The OCR engine in ocr/engine.py probably receives the wrong window bounds as a result.
```

---

### BUG: AX Tree Is Massively Over-Verbose (Token Waste)
**Severity: High**

`get_screen_state(window="Chrome")` returned **437 elements** including the ENTIRE macOS menu bar hierarchy — every item in Apple menu, Chrome menu, File, Edit, View, History, Bookmarks, Profiles, Tab, Window, and Help menus. This is hundreds of AX nodes that are never useful for understanding what's on screen.

The actual page content (the Twitter feed) was **completely absent** from the AX output. All 437 elements were chrome UI and menu items.

**Impact:** This wastes ~2000+ tokens on menu bar noise while providing zero information about what the user is actually looking at. The reasoning model gets a wall of `[AXMenuItem "Sleep"]` and `[AXMenuItem "Shut Down…"]` instead of tweet content.

**Fix (two parts):**
1. **Filter out menu bar entirely** unless a menu is actively open/expanded. The menu bar is static OS chrome — it never changes and never contains useful state.
2. **For Chrome specifically**, the AX tree doesn't expose web page content — only window frames and tab groups. This is a known macOS limitation. For browser windows, Lumen should automatically fall back to OCR or flag that AX data is incomplete.

**Claude Code prompt:**
```
In src/lumen/ax/reader.py and serializer.py, the AX tree output includes the entire macOS menu bar (Apple menu, app menus, every menu item). This wastes thousands of tokens. Changes needed:

1. In reader.py, skip AXMenuBar and its children entirely during tree traversal (unless a menu is actively focused/open). Add a filter that excludes role=="AXMenuBar" subtrees.

2. In serializer.py, add a post-filter that strips any remaining menu bar nodes before serialization.

3. Add a heuristic: if the AX tree for a window contains fewer than 10 "content" nodes (non-menu, non-chrome), emit a warning flag in the output indicating the AX tree lacks content and OCR should be used instead. This is especially important for Chrome, where web content isn't exposed via AX.

4. Consider adding a max_elements parameter to get_screen_state that caps output at a useful size (e.g., 100 elements).
```

---

### IMPROVEMENT: AX Falls Back Poorly for Web Content
**Severity: High**

The hybrid architecture (AX as primary, vision/OCR as supplement) breaks down for the most common use case: **browser windows**. Chrome's web content simply isn't in the AX tree on macOS. The current architecture assumes AX covers 80% of content, but for browser workflows that number is closer to 0%.

**Suggestion:** For windows identified as browsers (Chrome, Safari, Arc, Firefox), automatically run OCR as the primary perception method instead of AX. AX should be secondary for browsers (just to get tab titles, URL bar content, etc.).

**Claude Code prompt:**
```
In src/lumen/orchestrator.py, add browser-aware perception routing:

1. Detect if the focused app is a browser (match against known browser bundle IDs or process names: "Google Chrome", "Safari", "Arc", "Firefox", "Brave", etc.)

2. For browser windows, invert the perception priority:
   - PRIMARY: OCR (run on every meaningful frame change)
   - SECONDARY: AX (only for chrome-level info: tab titles, URL, button states)

3. For non-browser apps, keep current behavior (AX primary, OCR/vision supplementary)

This should be configurable via a dict mapping app names to perception strategies. The current 5-second vision cooldown is way too long for browser workflows where OCR is the only source of page content.
```

---

### IMPROVEMENT: `scroll_and_read` Should Be the Default Pattern
**Severity: Medium**

The `lumen_scroll_and_read` tool (scroll + OCR in ~400ms) is the most useful tool for browsing workflows, but it's treated as a convenience method. Given that browser AX trees are empty, this should be the **primary interaction pattern** for web browsing — effectively replacing the screenshot→process→act loop.

**Suggestion:** Create a higher-level `browse` tool that chains scroll_and_read with state diffing to continuously stream page content changes as the user scrolls.

---

### IMPROVEMENT: OCR Output Lacks Structure
**Severity: Medium**

OCR output is raw text sorted top-to-bottom, left-to-right. For a Twitter feed, this means tweet content, usernames, timestamps, engagement metrics, and sidebar content are all jumbled together. The reasoning model has to parse this mess.

**Suggestion:** Add column-aware OCR grouping. Twitter (and most web apps) have a clear column layout. OCR regions that fall within x-coordinate bands should be grouped together, with separators like `--- sidebar ---` or `--- main feed ---`.

**Claude Code prompt:**
```
In src/lumen/ocr/engine.py, add a post-processing step that groups OCR regions into spatial columns:

1. After getting all OCR regions, compute a histogram of x-coordinates
2. Identify column boundaries (large gaps in the x-histogram)
3. Group regions by column
4. Add column headers to the output (e.g., "[LEFT SIDEBAR]", "[MAIN CONTENT]", "[RIGHT SIDEBAR]")
5. Within each column, sort top-to-bottom as currently done

This would make the OCR output far more useful for reasoning models trying to understand page layout.
```

---

## Part 2: Competitive Intelligence from Twitter (March 2-5, 2026)

### Direct Competitors & Threats

**1. JARVIS by @Kajutek2006 (Shipped Mar 1)**
- Fully local: Ollama + Whisper + Kokoro
- Screen vision/OCR → clicks → tool chaining → memory → Iron Man HUD + streaming TTS
- Open source: github.com/PanPenek/jarvis
- **Assessment:** This is the "someone else wires it up first" scenario your thesis warned about. However, it appears to be a personal project, not an MCP server. No MCP transport layer = not composable with the broader ecosystem. Lumen's MCP integration is the differentiator.

**2. DeskGenie by @hemantvirmani (In development, ~8h ago)**
- Desktop agent, repo available on request
- Replying to @forwarddeploy — suggests a community forming around desktop agents
- **Assessment:** Early stage, worth monitoring

**3. @MaxMedawar's VLA Agent (Started Mar 3)**
- "Day 1 of VLA agent dev"
- Shipped 8B vision-language-action pipeline
- Key finding: "smaller models work better than expected for UI grounding"
- Planning to upgrade to Qwen 3.5 for production
- "Vibe-coded with Claude. 0 traditional coding."
- **Assessment:** Validates your thesis. The "smaller models work better" data point is particularly relevant — suggests the 4B might be overkill for the fast loop, and even the 0.8B might handle more than just change detection.

### Model Layer Signals

**4. Qwen 3.5-0.8B as Local OCR Champion**
- @Gun_tello (Mar 2): "Qwen3.5-0.8b in q8 is the fastest local OCR I've tested doing 137 tok/s at RTX 3060 mobile with 6Gb VRAM"
- **Assessment:** On an M-series Mac with MLX, should be even faster. This validates using the 0.8B as a fast-loop OCR engine rather than just a change detector.

**5. dots.ocr vs DeepSeek-OCR2 (Mar 4)**
- @andrejusb: Local OCR comparison running on MLX-VLM in FP16
- dots.ocr (by RedNote) beats DeepSeek-OCR2 in accuracy
- DeepSeek-OCR2 is faster
- Both run locally on Apple Silicon via MLX
- **Assessment:** These are purpose-built OCR models, not general VLMs. Lumen currently uses Apple's Vision framework for OCR. These MLX-based alternatives could be significantly better for screen text recognition. Worth benchmarking against Apple Vision.

**6. Chinese AI Community Moving Fast on Vision Agents**
- @GoSailGlobal (Jason Zhu, Mar 3): Building a Vision Agent based on Qwen 3.5, "sensing external environment and responding"
- @VivianLiu1682 (Mar 3): "This vision agent paired with local small models — it's the spring of intelligent hardware"
- **Assessment:** The Chinese open-source community (which produced Qwen) is actively building on top of it. Expect rapid iteration.

### Market Signals

**7. Microsoft 365 Per-Agent Licensing**
- @juust (2h ago): "#Microsoft365 want to sell software licenses per desktop agent for 365 #AI functionality"
- **Assessment:** Microsoft is already pricing desktop agents as a product category. This validates the market.

**8. Claude Tops US App Store**
- Trending on Twitter: "Claude App Tops U.S. App Store Chart Over ChatGPT Amid OpenAI Backlash" (16h ago, 7,414 posts)
- **Assessment:** Anthropic is winning consumer mindshare. Cowork/Lumen benefits from this halo effect.

---

## Part 3: Prioritized Improvement Recommendations

### Must-Do (This Week)
1. **Fix window resolution bug** — OCR is broken for Chrome. This blocks all browser workflows.
2. **Filter AX menu bar noise** — 437 elements of garbage is actively harmful to reasoning quality.
3. **Browser-aware perception routing** — Invert AX/OCR priority for browser windows.

### Should-Do (Next Sprint)
4. **Benchmark dots.ocr and DeepSeek-OCR2 via MLX** against Apple Vision framework for screen text. If accuracy is better (likely), swap in as OCR engine.
5. **Benchmark Qwen 3.5-0.8B as OCR engine** — at 137 tok/s on weaker hardware, it might beat Apple Vision for structured UI text while also providing semantic understanding.
6. **Add column-aware OCR grouping** — makes output dramatically more useful for web content.

### Consider (Roadmap)
7. **MCP streaming transport** — The thesis's Layer 1. Nobody has shipped this yet. Being the first MCP server with subscription/event-stream for live screen state would be a massive differentiator.
8. **Study JARVIS's architecture** (github.com/PanPenek/jarvis) — They've shipped the end-to-end loop. Learn from what works, but note they lack MCP integration.
9. **MLX inference instead of Ollama** — For Apple Silicon, MLX is significantly faster than Ollama for local inference. The dots.ocr and DeepSeek-OCR2 comparisons are already using MLX-VLM.

---

## Part 4: Self-Reflection on Using Lumen

As a reasoning model consuming Lumen's MCP tools during this session, here's what I experienced:

- **`get_screen_state` was useless for Chrome** — 437 menu items, zero page content. I never used it again after the first call.
- **`lumen_ocr_window` read the wrong window every time** — I gave up on it and relied entirely on Chrome's screenshot-based tools.
- **`lumen_scroll_and_read` is the most promising tool** but I didn't use it because OCR was targeting the wrong window.
- **Chrome's screenshot + DOM tools were 100x more useful** than Lumen's tools for this task. That's the gap Lumen needs to close.
- **The value proposition is real though** — if OCR was targeting the right window and returning structured output, it would be far cheaper and faster than screenshots. The architecture is right; the implementation has critical bugs.

The irony: Lumen exists to replace screenshot-based perception, but during this dogfood session I had to fall back to screenshots because Lumen's perception was broken for the most common use case (browser windows).
