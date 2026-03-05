"""
Benchmark 3: Deep inference analysis
- Check what the models actually output
- Test with minimal token limits
- Find practical throughput floor
"""
import json
import base64
import time
import urllib.request
import os

IMAGE_PATH = os.path.join(os.path.dirname(__file__), "synthetic_ui.png")

MINIMAL_PROMPT = """List the UI elements visible in this screenshot. Be extremely brief. One line only."""

NOTHINK_MINIMAL = """/no_think
List the UI elements visible in this screenshot. Be extremely brief. One line only."""


def ollama_generate(model: str, image_path: str, prompt: str, num_predict: int = 128) -> dict:
    with open(image_path, "rb") as f:
        image_b64 = base64.b64encode(f.read()).decode()

    payload = json.dumps({
        "model": model,
        "prompt": prompt,
        "images": [image_b64],
        "stream": False,
        "options": {"num_predict": num_predict},
    }).encode()

    req = urllib.request.Request(
        "http://localhost:11434/api/generate",
        data=payload,
        headers={"Content-Type": "application/json"},
    )

    start = time.perf_counter()
    with urllib.request.urlopen(req, timeout=120) as resp:
        result = json.loads(resp.read().decode())
    elapsed = time.perf_counter() - start

    return {
        "total_s": elapsed,
        "response": result.get("response", ""),
        "eval_count": result.get("eval_count", 0),
        "eval_duration_ns": result.get("eval_duration", 0),
        "prompt_eval_count": result.get("prompt_eval_count", 0),
        "prompt_eval_duration_ns": result.get("prompt_eval_duration", 0),
    }


def main():
    print("=" * 60)
    print("BENCHMARK 3: Deep Inference Analysis")
    print("=" * 60)

    for model in ["qwen3.5:4b", "qwen3.5:9b"]:
        print(f"\n{'━' * 60}")
        print(f"MODEL: {model}")
        print(f"{'━' * 60}")

        # Warm up
        print("  Warming up...")
        ollama_generate(model, IMAGE_PATH, "Hi", num_predict=5)

        # Test 1: Check raw output (what does the model actually say?)
        print("\n  --- Raw output check (128 tokens) ---")
        r = ollama_generate(model, IMAGE_PATH, MINIMAL_PROMPT, num_predict=128)
        print(f"  Time: {r['total_s']:.2f}s")
        print(f"  Prompt tokens: {r['prompt_eval_count']}")
        print(f"  Generated tokens: {r['eval_count']}")
        print(f"  Prompt eval: {r['prompt_eval_duration_ns']/1e9:.3f}s")
        print(f"  Generation: {r['eval_duration_ns']/1e9:.3f}s")
        print(f"  Response repr: {repr(r['response'][:300])}")

        # Test 2: No-think output
        print("\n  --- No-think output check (128 tokens) ---")
        r2 = ollama_generate(model, IMAGE_PATH, NOTHINK_MINIMAL, num_predict=128)
        print(f"  Time: {r2['total_s']:.2f}s")
        print(f"  Generated tokens: {r2['eval_count']}")
        print(f"  Prompt eval: {r2['prompt_eval_duration_ns']/1e9:.3f}s")
        print(f"  Generation: {r2['eval_duration_ns']/1e9:.3f}s")
        print(f"  Response repr: {repr(r2['response'][:300])}")

        # Test 3: Minimal generation (16 tokens) - latency floor
        print("\n  --- Minimal generation (16 tokens) ---")
        for num_pred in [16, 32, 64]:
            r3 = ollama_generate(model, IMAGE_PATH, MINIMAL_PROMPT, num_predict=num_pred)
            gen_time = r3['eval_duration_ns'] / 1e9
            prompt_time = r3['prompt_eval_duration_ns'] / 1e9
            tok_s = r3['eval_count'] / gen_time if gen_time > 0 else 0
            print(f"  {num_pred} tok limit: total={r3['total_s']:.2f}s "
                  f"prompt={prompt_time:.3f}s gen={gen_time:.3f}s "
                  f"actual_tokens={r3['eval_count']} ({tok_s:.1f} tok/s)")

    # Summary
    print(f"\n{'=' * 60}")
    print("ANALYSIS")
    print(f"{'=' * 60}")
    print("""
Key question: Can we hit the <100ms/frame target from the brief?

Bottleneck breakdown:
  1. Image prompt eval (encoding the screenshot into the model)
     - This runs ONCE per image and cannot be avoided
     - If this is >100ms, we cannot hit 10fps even with zero generation

  2. Text generation (producing the structured description)
     - Proportional to output length
     - Shorter outputs = faster, but less information

  3. The practical question: what's the MINIMUM useful output?
     - Change detection: "changed" vs "unchanged" = 1-2 tokens
     - Minimal description: ~20-30 tokens
     - Full structured description: ~50-100 tokens
""")


if __name__ == "__main__":
    main()
