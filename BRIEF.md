# Real-Time MCP Vision Layer: Project Brief

## The Problem

Current AI agents that control computers are **screenshot-based**. The loop works like this: take a screenshot → process it through a multimodal vision model → decide what to click → take another screenshot → repeat. It's like a human using a computer with their eyes closed, opening them for one frame, acting, then closing them again.

This creates three bottlenecks:

1. **Vision inference latency.** Every screenshot needs to be processed through a multimodal model, which takes hundreds of milliseconds to seconds. A human processes visual information continuously at ~60fps. Current AI computer use operates at ~0.5-1fps with full reasoning — a 60-120x speed disadvantage on perception alone.

2. **No feedback loop.** A human's hand-eye coordination is a continuous loop — you see the cursor moving in real time and adjust. Current computer use has no feedback loop between actions. It's click → wait → screenshot → evaluate → click again. Every action is open-loop, which is why agents click the wrong spot and don't realize it until the next screenshot.

3. **Cost.** Every screenshot is thousands of image tokens. A 5-minute human task might require 50-100 screenshots. At Opus-level pricing, that's genuinely expensive. The economic constraint forces fewer screenshots, which forces less situational awareness, which forces slower operation.

---

## The Landscape Right Now (Early 2026)

### What exists today

- **MCP (Model Context Protocol)** — Anthropic's open standard for how AI models talk to external tools and services. Think of it as a universal plug system. There are already dedicated MCP connectors for specific apps (Figma, Gmail, Slack, Google Calendar, etc.) that let AI agents interact with those apps directly through APIs, bypassing the visual layer entirely.

- **Claude in Chrome** — Anthropic's browser agent. Already has `read_page` (reads the accessibility tree/DOM), `find` (locates elements by natural language), and `form_input` (fills fields directly). All text-based, all fast, all cheap. But still falls back to screenshots constantly because the vision approach is more reliable as a fallback.

- **Cowork** — Anthropic's desktop agent. Uses MCP connectors and computer use. For Chrome tasks, it's heavily screenshot-dependent. For apps with MCP connectors, it's fast. For everything else, it's slow.

- **OpenClaw (now owned by OpenAI)** — Open-source unconstrained desktop agent. Model-agnostic, runs on your machine, executes multi-step tasks across any application, no sandbox. OpenAI's acquisition signals the market that everyone wants autonomous live agents on computers.

- **Google Project Astra** — Already demos real-time video understanding on phones. Processing camera feeds, maintaining memory, responding conversationally with near-zero latency. Hasn't been pointed at a computer screen for agentic control yet, but the underlying capability exists.

- **Google Project Mariner** — Browser agent side. Understands and reasons across information on your screen, including pixels and web elements.

### The gap

For apps with dedicated MCP connectors, agents are already fast and cheap — they interact via structured text/API calls, not vision. The problem is the **long tail**: thousands of applications that *don't* have MCP connectors and where the only way an agent can interact with them is by looking at the screen. This is where the screenshot bottleneck kills performance.

Nobody has shipped a general-purpose solution for this middle ground — making AI agents work fast and cheaply with *any* application, not just the ones with dedicated connectors.

---

## The Project: A Local Vision-to-Text Layer for MCP

### Core concept

Build a lightweight local application that continuously watches the screen and converts what it sees into **structured text descriptions** in real time. This structured text then streams through MCP to the reasoning model. You're converting an expensive vision problem into a cheap text problem at the edge, before it ever hits the cloud API.

Instead of sending a 1000×1000 pixel screenshot (thousands of image tokens) every action, you're sending a tiny structured text payload like:

```
button: Submit, field: email=empty, dropdown: status=open
```

That's maybe 50 tokens instead of 3000+. Every interaction costs **50-60x less** in API fees, and the model processes it 50-60x faster because text inference is dramatically cheaper and faster than vision inference.

### Architecture (Three layers)

#### Layer 1: Streaming MCP transport

Right now MCP is request-response — the model asks for something, the server returns it. Live screen state is a stream, not a request. You need a streaming transport where the MCP server continuously pushes frame data (or scene descriptions) to the model without being asked.

This means supporting a subscription/event stream pattern: "subscribe to screen state, push me updates when things change." WebSockets or server-sent events could handle it. This is a protocol-level change but not a huge one.

#### Layer 2: Local vision-to-text model

You can't stream raw frames to a cloud API — the bandwidth and cost are insane. So you run something small locally (a fine-tuned CLIP variant, small LLaVA, PaliGemma, or similar lightweight multimodal model) that converts frames into structured scene descriptions in real time.

The local model outputs text like:

```
chrome browser open, gmail compose window, to field empty, cursor in subject line
```

This is what streams through MCP to the reasoning model. You're converting expensive vision into cheap text at the edge.

The reasoning model (Claude, GPT, Gemini, whatever) only gets called when the agent needs to **make a decision**. The small model watches continuously. The big model thinks occasionally. You decouple seeing from thinking.

#### Layer 3: State diffing

You don't push every frame's full scene description — you push diffs. Like:

```
subject line now contains 'Q3 Report', cursor moved to body field
```

This keeps the token stream tiny. The reasoning model only processes what actually changed. Same principle as video compression — send keyframes occasionally, send deltas constantly.

### The two-loop architecture

- **Fast loop (local, cheap):** Screen capture at 20-30fps → frame diffing (only send when something changes) → lightweight local vision model converts changed frames to structured text → streams to MCP
- **Slow loop (cloud, expensive):** Reasoning model receives structured text stream → makes decisions only when needed → issues action commands back through MCP → action execution engine translates to native OS events

The watching is cheap and fast. The thinking is expensive and rare. Decoupling them is the whole insight.

---

## Technical Approach

### What you'd actually build (MVP)

1. **Screen capture daemon** — Captures at 20-30fps, runs frame diffing so you only process frames where something actually changed on screen.

2. **Local vision model** — Fine-tuned small multimodal model (LLaVA, PaliGemma, or similar) trained on a dataset of screenshot → structured description pairs. The training data generation is the key task: screenshot common applications in various states, write structured text descriptions of what's on screen, fine-tune the model on these pairs. A team that generates a good training dataset could fine-tune something usable in about a month.

3. **MCP streaming server** — Wraps the vision model output as an MCP server that any reasoning model can subscribe to. Model-agnostic — works with Claude, GPT, Gemini, local models.

4. **Action execution engine** — Translates model commands back into native OS events (clicks, keystrokes). Can also route through accessibility APIs on macOS (excellent support) or Windows UI Automation.

5. **Hybrid fallback** — For apps that DO have dedicated MCP connectors (Slack, Gmail, Figma, etc.), route through those directly. The vision layer is the fallback for everything that doesn't have a connector, not a replacement for structured access where it already exists.

### Key technical decisions

- **Target 5-10fps of structured text output**, not 30fps. You don't need real-time video processing — you need enough temporal resolution that the agent doesn't miss UI state changes. 5-10fps is plenty for most desktop workflows.

- **macOS first.** macOS has excellent accessibility APIs that give you a lot of structured data for free. Windows UI Automation is decent but less consistent. Start where the structured data is richest.

- **The training dataset is the hard part, not the model.** Generating high-quality screenshot → structured description pairs across dozens of common applications in hundreds of states is labor-intensive but not technically difficult. This is the work that takes time.

- **Latency target: local vision model needs to process a frame in <100ms on consumer hardware** (M-series Mac). That's achievable with a small enough model but requires careful architecture choices.

### What the demo looks like

Split screen: someone using their computer normally on the left. On the right, a live structured text stream of what the AI "sees," with a reasoning model making decisions and issuing actions in real time. The agent seamlessly switches between apps at near-real-time speed without ever taking a visible screenshot.

That demo is fundable. Post it on HN and Twitter, the developer community picks it up organically because it solves the exact bottleneck everyone building agents is hitting right now.

---

## How This Enhances MCP Workflows Outside Dedicated Connectors

### The connector coverage problem

MCP works beautifully when an app has a dedicated connector — Figma MCP, Gmail MCP, Slack MCP, etc. The agent talks directly to the app's API, gets structured data back, acts on it. Fast, cheap, reliable.

But most software doesn't have an MCP connector. Enterprise apps (SAP, Workday, ServiceNow, Epic), niche tools, legacy software, any desktop application that only has a GUI — these are invisible to MCP today. The only way an agent can interact with them is through screenshot-based computer use, which is the slow/expensive path.

This project fills that gap. For any application visible on screen, the local vision model generates structured text descriptions that look functionally identical to what a dedicated MCP connector would provide. The reasoning model doesn't know or care whether it's getting data from a native Slack MCP connector or from the vision layer watching the Slack window — it's all structured text either way.

### The universal adapter effect

Think of this as a **universal MCP adapter that works with any application by default**. No integration work needed per-app. The vision model watches whatever's on screen and provides structured access. Over time, you can build app-specific fine-tunings that improve accuracy for popular applications, but the base model works everywhere out of the box.

This is the piece that makes MCP go from "works great with 50 apps that have connectors" to "works with everything on your computer."

---

## Cost Analysis

### Current state (screenshot-based)

- Full screenshot = ~3000-5000 image tokens per frame
- At Opus pricing, a 5-minute task requiring 50 screenshots = expensive
- Running an agent continuously = hundreds of dollars/day

### With this project (structured text)

- Structured text description = ~50-100 tokens per frame
- 50-60x cost reduction per interaction
- Running the local vision model = negligible (runs on your hardware)
- Cloud reasoning calls only when decisions needed, not every frame
- Continuous agent operation approaches $2-3/hour on cheap models (Gemini Flash)
- **Already below minimum wage in most developed countries** — the cost barrier is collapsing

### Token pricing trends

GPT-4-level performance cost ~$30/million tokens in early 2023. By 2026, equivalent capability runs at $0.08-0.60/million tokens. ~100x collapse in two years, accelerating to ~200x/year recently. Vision tokens specifically: on Gemini, each image = ~258 tokens regardless of resolution. At Flash pricing, that's fractions of a cent per frame. You could afford hundreds of screenshots per minute and still be cheaper than any human worker.

---

## Competitive Landscape & Timing

### Who could build this

- **Google** — Closest on vision (Astra + Mariner). If they combine Astra's real-time video with Mariner's browser control at Google I/O, they could ship this capability natively. But Google ships products, not middleware.
- **Apple** — Best accessibility APIs + best on-device ML hardware (Neural Engine). Could build at the OS level. But Apple moves slow and wouldn't open-source it.
- **Microsoft** — UI Automation framework + Copilot integration. Could embed in Windows. Same slow platform vendor dynamic.
- **Anthropic** — Could extend Cowork. Already has the MCP infrastructure. Currently cautious for safety/regulatory reasons.

### Why the window exists

Big companies don't build middleware — they wait for a startup to validate it, then acquire or replicate. None of the above are building this right now because it's a niche infrastructure component, not a consumer feature. That's the window.

### Gap estimate

6-12 months before a major player ships this natively. Possibly shorter if Google decides to combine Astra + Mariner at I/O (May 2026). The risk from below is the open-source community fine-tuning a good enough model and releasing it for free before you can monetize.

### Speed > polish

Ship something usable in 4-6 weeks. 80% accuracy on common apps is a month of work. 95% is six months. 99% is a year. But 80% is enough to demo, raise, and iterate. The moat isn't the model — it's being the first MCP vision server that people build on top of.

---

## Implementation Timeline (2-3 person team)

### Weeks 1-2: Foundation
- Build screen capture daemon with frame diffing
- Set up training data pipeline (screenshot → description pairs)
- Begin collecting training data across 10-15 common applications
- Scaffold the MCP streaming server

### Weeks 3-4: Core model
- Fine-tune small multimodal model (LLaVA / PaliGemma variant) on collected dataset
- Integrate model into the capture pipeline
- Basic MCP streaming working — structured text flowing from screen to protocol

### Weeks 5-6: Integration & demo
- Wire up to Claude/GPT as reasoning backend
- Build action execution engine (translate model commands → OS events)
- Hybrid routing: use native MCP connectors where available, vision layer as fallback
- Record demo video: split screen showing live structured text stream + agent acting

### Weeks 7-8: Polish & ship
- Improve accuracy on top 20 applications
- Performance optimization (battery life, CPU usage)
- Package as installable macOS app
- Open-source core, post demo on HN/Twitter

---

## Revenue Model (if this becomes a company)

- **Open-source core** — Daemon + vision model + major app adapters
- **Paid enterprise adapters** — SAP, Workday, ServiceNow, Epic (companies pay $50/seat/month for this software, would gladly pay $10/seat/month to automate it)
- **Managed hosted version** — For teams that don't want to run local inference
- **Premium app-specific models** — Higher-accuracy fine-tunes for popular enterprise apps
- **Enterprise tier** — Security, audit logging, compliance features

---

## Key References & Context

- **MCP (Model Context Protocol):** Anthropic's open standard for AI-tool communication. Think USB-C for AI agents. Docs at [modelcontextprotocol.io](https://modelcontextprotocol.io)
- **OpenClaw (acquired by OpenAI):** Open-source unconstrained desktop agent. Signals market validation for autonomous computer use.
- **Google Project Astra:** Real-time video understanding, near-zero latency. Currently phone-camera focused but same underlying tech applies to screen capture.
- **Google Project Mariner:** Browser agent that understands pixels + web elements for task completion.
- **Claude in Chrome / Cowork:** Anthropic's existing agents. Already use accessibility trees + DOM for structured interaction but fall back to screenshots frequently.
- **Accessibility APIs:** macOS Accessibility framework, Windows UI Automation — give you structured data about what's on screen without vision. The "free data" layer this project builds on top of.

---

## TL;DR

Build a lightweight local app that screen-captures at 20-30fps, diffs the frames, and only sends changed frames to a small local vision model for cheap real-time scene understanding — then routes structured text through MCP to a bigger model like Opus/GPT when it actually needs to make a decision. The watching is cheap and fast, the thinking is expensive and rare, and you decouple them so it feels like the AI is seeing your screen live instead of taking screenshots every few seconds. This fills the gap for every application that doesn't have a dedicated MCP connector, which is most of them.
