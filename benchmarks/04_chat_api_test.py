"""
Benchmark 4: Test via Ollama chat API + investigate empty responses
"""
import json
import base64
import time
import urllib.request
import os

IMAGE_PATH = os.path.join(os.path.dirname(__file__), "synthetic_ui.png")


def ollama_chat(model: str, image_path: str, prompt: str, num_predict: int = 64) -> dict:
    """Use the /api/chat endpoint instead of /api/generate."""
    with open(image_path, "rb") as f:
        image_b64 = base64.b64encode(f.read()).decode()

    payload = json.dumps({
        "model": model,
        "messages": [
            {
                "role": "user",
                "content": prompt,
                "images": [image_b64],
            }
        ],
        "stream": False,
        "options": {"num_predict": num_predict},
    }).encode()

    req = urllib.request.Request(
        "http://localhost:11434/api/chat",
        data=payload,
        headers={"Content-Type": "application/json"},
    )

    start = time.perf_counter()
    with urllib.request.urlopen(req, timeout=180) as resp:
        result = json.loads(resp.read().decode())
    elapsed = time.perf_counter() - start

    msg = result.get("message", {})
    return {
        "total_s": elapsed,
        "content": msg.get("content", ""),
        "role": msg.get("role", ""),
        "eval_count": result.get("eval_count", 0),
        "eval_duration_ns": result.get("eval_duration", 0),
        "prompt_eval_count": result.get("prompt_eval_count", 0),
        "prompt_eval_duration_ns": result.get("prompt_eval_duration", 0),
        "raw_keys": list(result.keys()),
    }


def ollama_generate_stream(model: str, image_path: str, prompt: str, num_predict: int = 64) -> dict:
    """Use streaming to see individual tokens."""
    with open(image_path, "rb") as f:
        image_b64 = base64.b64encode(f.read()).decode()

    payload = json.dumps({
        "model": model,
        "prompt": prompt,
        "images": [image_b64],
        "stream": True,
        "options": {"num_predict": num_predict},
    }).encode()

    req = urllib.request.Request(
        "http://localhost:11434/api/generate",
        data=payload,
        headers={"Content-Type": "application/json"},
    )

    start = time.perf_counter()
    tokens = []
    with urllib.request.urlopen(req, timeout=180) as resp:
        for line in resp:
            chunk = json.loads(line.decode())
            if "response" in chunk:
                tokens.append(chunk["response"])
    elapsed = time.perf_counter() - start

    full_response = "".join(tokens)
    return {
        "total_s": elapsed,
        "response": full_response,
        "response_repr": repr(full_response[:500]),
        "num_tokens": len(tokens),
        "first_10_tokens_repr": [repr(t) for t in tokens[:10]],
        "last_10_tokens_repr": [repr(t) for t in tokens[-10:]],
    }


def main():
    print("=" * 60)
    print("BENCHMARK 4: Chat API & Response Investigation")
    print("=" * 60)

    model = "qwen3.5:4b"

    # Warm up
    print(f"\nWarming up {model}...")
    ollama_chat(model, IMAGE_PATH, "hi", num_predict=5)

    # Test 1: Chat API with image
    print(f"\n--- Chat API: image description (64 tokens) ---")
    r = ollama_chat(model, IMAGE_PATH, "What UI elements do you see? Brief list.", num_predict=64)
    print(f"  Time: {r['total_s']:.2f}s")
    print(f"  Prompt tokens: {r['prompt_eval_count']}")
    print(f"  Generated: {r['eval_count']} tokens")
    print(f"  Prompt eval: {r['prompt_eval_duration_ns']/1e9:.3f}s")
    print(f"  Generation: {r['eval_duration_ns']/1e9:.3f}s")
    print(f"  Content repr: {repr(r['content'][:500])}")
    print(f"  Content length: {len(r['content'])}")
    print(f"  Raw keys: {r['raw_keys']}")

    # Test 2: Streaming to see individual tokens
    print(f"\n--- Streaming: see individual tokens ---")
    r2 = ollama_generate_stream(model, IMAGE_PATH, "What UI elements do you see? Brief list.", num_predict=32)
    print(f"  Time: {r2['total_s']:.2f}s")
    print(f"  Token count: {r2['num_tokens']}")
    print(f"  First 10 tokens: {r2['first_10_tokens_repr']}")
    print(f"  Last 10 tokens: {r2['last_10_tokens_repr']}")
    print(f"  Full response repr: {r2['response_repr']}")

    # Test 3: Text-only (no image) to verify model works
    print(f"\n--- Text-only test (no image) ---")
    payload = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": "What is 2+2? Reply with just the number."}],
        "stream": False,
        "options": {"num_predict": 16},
    }).encode()
    req = urllib.request.Request(
        "http://localhost:11434/api/chat",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    start = time.perf_counter()
    with urllib.request.urlopen(req, timeout=60) as resp:
        result = json.loads(resp.read().decode())
    elapsed = time.perf_counter() - start
    content = result.get("message", {}).get("content", "")
    print(f"  Time: {elapsed:.2f}s")
    print(f"  Content: {repr(content)}")
    print(f"  Tokens: {result.get('eval_count', 0)}")

    # Test 4: Chat API with no-think
    print(f"\n--- Chat API: /no_think mode (64 tokens) ---")
    r3 = ollama_chat(model, IMAGE_PATH, "/no_think\nBriefly list the UI elements visible.", num_predict=64)
    print(f"  Time: {r3['total_s']:.2f}s")
    print(f"  Content repr: {repr(r3['content'][:500])}")
    print(f"  Content length: {len(r3['content'])}")
    print(f"  Generated: {r3['eval_count']} tokens")


if __name__ == "__main__":
    main()
