"""
Benchmark 1: Screen Capture Performance
Tests: capture speed, frame size, basic pixel diffing
"""
import subprocess
import time
import tempfile
import os


def capture_screenshot_screencapture(output_path: str) -> float:
    """macOS screencapture command - baseline approach."""
    start = time.perf_counter()
    subprocess.run(
        ["screencapture", "-x", "-C", output_path],
        capture_output=True,
    )
    elapsed = time.perf_counter() - start
    return elapsed


def test_pil_load_and_resize(image_path: str) -> dict:
    """Test loading + resizing a screenshot with Pillow."""
    from PIL import Image

    # Load
    start = time.perf_counter()
    img = Image.open(image_path)
    img.load()
    load_time = time.perf_counter() - start

    original_size = img.size
    file_size = os.path.getsize(image_path)

    results = {
        "original_size": original_size,
        "file_size_kb": file_size / 1024,
        "load_time_ms": load_time * 1000,
    }

    # Resize to common inference sizes
    for target in [(1024, 1024), (768, 768), (512, 512)]:
        start = time.perf_counter()
        resized = img.resize(target, Image.LANCZOS)
        resize_time = time.perf_counter() - start
        results[f"resize_to_{target[0]}_ms"] = resize_time * 1000

    return results


def test_pixel_diff(image_path: str) -> dict:
    """Test basic pixel-level diffing cost."""
    from PIL import Image
    import hashlib

    img = Image.open(image_path)
    img.load()

    # Full-res hash
    start = time.perf_counter()
    pixels = img.tobytes()
    hash1 = hashlib.md5(pixels).hexdigest()
    hash_time = time.perf_counter() - start

    # Downscaled diff (more practical for change detection)
    start = time.perf_counter()
    small = img.resize((256, 256), Image.NEAREST)
    small_pixels = small.tobytes()
    hash2 = hashlib.md5(small_pixels).hexdigest()
    small_hash_time = time.perf_counter() - start

    return {
        "full_res_hash_ms": hash_time * 1000,
        "full_res_bytes_mb": len(pixels) / (1024 * 1024),
        "downscaled_hash_ms": small_hash_time * 1000,
        "downscaled_bytes_kb": len(small_pixels) / 1024,
    }


def test_continuous_capture(n_frames: int = 20) -> dict:
    """Simulate continuous capture at max speed."""
    with tempfile.TemporaryDirectory() as tmpdir:
        times = []
        for i in range(n_frames):
            path = os.path.join(tmpdir, f"frame_{i}.png")
            t = capture_screenshot_screencapture(path)
            times.append(t)

        return {
            "frames": n_frames,
            "total_time_s": sum(times),
            "avg_ms": (sum(times) / len(times)) * 1000,
            "min_ms": min(times) * 1000,
            "max_ms": max(times) * 1000,
            "effective_fps": n_frames / sum(times),
        }


def main():
    print("=" * 60)
    print("BENCHMARK 1: Screen Capture Performance")
    print("=" * 60)

    tmpdir = os.path.join(os.path.dirname(__file__), "_tmp")
    os.makedirs(tmpdir, exist_ok=True)
    png_path = os.path.join(tmpdir, "capture.png")

    try:
        # Test 1: Single capture timing
        print("\n--- Single Capture Timing (5 runs) ---")
        times = []
        for i in range(5):
            t = capture_screenshot_screencapture(png_path)
            times.append(t)
            print(f"  Run {i+1}: {t*1000:.1f}ms")
        avg = sum(times) / len(times)
        print(f"  Average: {avg*1000:.1f}ms")
        print(f"  Theoretical max FPS: {1/avg:.1f}")

        if not os.path.exists(png_path):
            print("\n  WARNING: screencapture produced no file (no display?)")
            print("  Skipping image-dependent tests.")
            diff_results = {"downscaled_hash_ms": 0}
        else:
            # Test 2: Image loading and resizing
            print("\n--- Image Load & Resize ---")
            results = test_pil_load_and_resize(png_path)
            for k, v in results.items():
                if isinstance(v, float):
                    print(f"  {k}: {v:.2f}")
                else:
                    print(f"  {k}: {v}")

            # Test 3: Pixel diffing cost
            print("\n--- Pixel Diffing Cost ---")
            diff_results = test_pixel_diff(png_path)
            for k, v in diff_results.items():
                print(f"  {k}: {v:.2f}")

    finally:
        import shutil
        shutil.rmtree(tmpdir, ignore_errors=True)

    # Test 4: Continuous capture
    print("\n--- Continuous Capture (20 frames) ---")
    cont = test_continuous_capture(20)
    for k, v in cont.items():
        if isinstance(v, float):
            print(f"  {k}: {v:.2f}")
        else:
            print(f"  {k}: {v}")

    print("\n" + "=" * 60)
    print("CAPTURE BENCHMARK COMPLETE")
    print("=" * 60)
    print("\nSummary:")
    print(f"  Capture is {'FAST ENOUGH' if cont['effective_fps'] > 10 else 'TOO SLOW'} for 10fps target")
    print(f"  Effective capture FPS: {cont['effective_fps']:.1f}")
    print(f"  Frame diffing adds: {diff_results.get('downscaled_hash_ms', 0):.1f}ms overhead")


if __name__ == "__main__":
    main()
