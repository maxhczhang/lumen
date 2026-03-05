"""
Benchmark 2: Qwen 3.5 Vision Inference
Tests: latency, output quality, structured text generation
"""
import subprocess
import time
import tempfile
import os
import json
import base64

STRUCTURED_PROMPT = """Describe what you see on this screen in a compact structured format. Output ONLY the structured description, no explanation.

Format:
app: [application name]
window_title: [title]
elements: [comma-separated list of visible UI elements with their states]
text_fields: [field_name=value pairs]
focused: [currently focused element]
notable: [anything noteworthy about the current state]"""

STRUCTURED_PROMPT_NOTHINK = """/no_think
Describe what you see on this screen in a compact structured format. Output ONLY the structured description, no explanation.

Format:
app: [application name]
window_title: [title]
elements: [comma-separated list of visible UI elements with their states]
text_fields: [field_name=value pairs]
focused: [currently focused element]
notable: [anything noteworthy about the current state]"""


def capture_screenshot(output_path: str):
    """Capture a screenshot for inference testing."""
    subprocess.run(["screencapture", "-x", "-C", output_path], capture_output=True)


def run_ollama_vision(model: str, image_path: str, prompt: str) -> dict:
    """Run a vision model via Ollama API and measure performance."""
    import urllib.request

    with open(image_path, "rb") as f:
        image_b64 = base64.b64encode(f.read()).decode()

    payload = json.dumps({
        "model": model,
        "prompt": prompt,
        "images": [image_b64],
        "stream": False,
        "options": {
            "num_predict": 256,
        }
    }).encode()

    req = urllib.request.Request(
        "http://localhost:11434/api/generate",
        data=payload,
        headers={"Content-Type": "application/json"},
    )

    start = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            result = json.loads(resp.read().decode())
        elapsed = time.perf_counter() - start

        return {
            "success": True,
            "total_time_s": elapsed,
            "response": result.get("response", ""),
            "eval_count": result.get("eval_count", 0),
            "eval_duration_ns": result.get("eval_duration", 0),
            "prompt_eval_count": result.get("prompt_eval_count", 0),
            "prompt_eval_duration_ns": result.get("prompt_eval_duration", 0),
            "tokens_per_second": (
                result.get("eval_count", 0) / (result.get("eval_duration", 1) / 1e9)
                if result.get("eval_duration", 0) > 0 else 0
            ),
            "prompt_tokens_per_second": (
                result.get("prompt_eval_count", 0) / (result.get("prompt_eval_duration", 1) / 1e9)
                if result.get("prompt_eval_duration", 0) > 0 else 0
            ),
        }
    except Exception as e:
        return {"success": False, "error": str(e), "total_time_s": time.perf_counter() - start}


def main():
    print("=" * 60)
    print("BENCHMARK 2: Qwen 3.5 Vision Inference")
    print("=" * 60)

    # Check which models are available
    result = subprocess.run(["ollama", "list"], capture_output=True, text=True)
    print(f"\nAvailable models:\n{result.stdout}")

    models_to_test = []
    for model in ["qwen3.5:4b", "qwen3.5:9b"]:
        if model.split(":")[0] in result.stdout.lower() or model in result.stdout:
            models_to_test.append(model)

    if not models_to_test:
        print("ERROR: No Qwen 3.5 models found. Pull with: ollama pull qwen3.5:4b")
        return

    print(f"Models to benchmark: {models_to_test}")

    # Use synthetic UI if no display available
    screenshot_path = os.path.join(os.path.dirname(__file__), "synthetic_ui.png")
    if not os.path.exists(screenshot_path):
        with tempfile.TemporaryDirectory() as tmpdir:
            screenshot_path = os.path.join(tmpdir, "screen.png")
            capture_screenshot(screenshot_path)

    if True:
        file_size = os.path.getsize(screenshot_path) / 1024
        print(f"\nUsing test image: {screenshot_path}")
        print(f"Screenshot size: {file_size:.0f}KB")

        for model in models_to_test:
            print(f"\n{'─' * 60}")
            print(f"MODEL: {model}")
            print(f"{'─' * 60}")

            # Warm-up run
            print("\n  Warm-up run (loading model into memory)...")
            warmup = run_ollama_vision(model, screenshot_path, "What do you see?")
            if not warmup["success"]:
                print(f"  ERROR: {warmup.get('error', 'unknown')}")
                continue
            print(f"  Warm-up: {warmup['total_time_s']:.1f}s")

            # Test 1: Standard prompt (with thinking)
            print("\n  --- Standard prompt (with thinking) ---")
            r = run_ollama_vision(model, screenshot_path, STRUCTURED_PROMPT)
            if r["success"]:
                print(f"  Total time: {r['total_time_s']:.2f}s")
                print(f"  Prompt eval: {r['prompt_eval_count']} tokens @ {r['prompt_tokens_per_second']:.1f} tok/s")
                print(f"  Generation: {r['eval_count']} tokens @ {r['tokens_per_second']:.1f} tok/s")
                print(f"  Prompt eval time: {r['prompt_eval_duration_ns']/1e9:.2f}s")
                print(f"  Generation time: {r['eval_duration_ns']/1e9:.2f}s")
                print(f"  Response preview:\n{'─'*40}")
                # Print first 500 chars of response
                resp_text = r['response'][:500]
                for line in resp_text.split('\n'):
                    print(f"    {line}")
                if len(r['response']) > 500:
                    print(f"    ... ({len(r['response'])} total chars)")
                print(f"{'─'*40}")

            # Test 2: No-think prompt
            print("\n  --- No-think prompt ---")
            r2 = run_ollama_vision(model, screenshot_path, STRUCTURED_PROMPT_NOTHINK)
            if r2["success"]:
                print(f"  Total time: {r2['total_time_s']:.2f}s")
                print(f"  Prompt eval: {r2['prompt_eval_count']} tokens @ {r2['prompt_tokens_per_second']:.1f} tok/s")
                print(f"  Generation: {r2['eval_count']} tokens @ {r2['tokens_per_second']:.1f} tok/s")
                print(f"  Prompt eval time: {r2['prompt_eval_duration_ns']/1e9:.2f}s")
                print(f"  Generation time: {r2['eval_duration_ns']/1e9:.2f}s")
                print(f"  Response preview:\n{'─'*40}")
                resp_text = r2['response'][:500]
                for line in resp_text.split('\n'):
                    print(f"    {line}")
                if len(r2['response']) > 500:
                    print(f"    ... ({len(r2['response'])} total chars)")
                print(f"{'─'*40}")

            # Speed comparison
            if r["success"] and r2["success"]:
                speedup = r["total_time_s"] / r2["total_time_s"] if r2["total_time_s"] > 0 else 0
                print(f"\n  No-think speedup: {speedup:.2f}x")

    print("\n" + "=" * 60)
    print("VISION INFERENCE BENCHMARK COMPLETE")
    print("=" * 60)
    print("\nKey metrics for feasibility:")
    print("  Target: <100ms prompt eval + <500ms generation = <600ms total")
    print("  At 5fps: need <200ms total per frame")
    print("  At 2fps: need <500ms total per frame")
    print("  At 1fps: need <1000ms total per frame")


if __name__ == "__main__":
    main()
