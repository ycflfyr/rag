from __future__ import annotations

import argparse
import json
import statistics
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description="Run a 10-worker HTTP question benchmark.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--requests", type=int, default=100)
    parser.add_argument("--concurrency", type=int, default=10)
    parser.add_argument("--out", default="tests/results/performance.json")
    args = parser.parse_args()
    questions = ["年假需要提前多久申请？", "P1 故障需要在多久内响应？", "如何申请办公设备？", "普通咨询应该多久回复？"]
    durations: list[float] = []
    errors: list[str] = []
    lock = threading.Lock()

    def worker(worker_index: int) -> None:
        for request_index in range(worker_index, args.requests, args.concurrency):
            payload = json.dumps({"question": questions[request_index % len(questions)]}, ensure_ascii=False).encode("utf-8")
            request = urllib.request.Request(args.base_url.rstrip("/") + "/api/ask", data=payload, headers={"Content-Type": "application/json"}, method="POST")
            started = time.perf_counter()
            try:
                with urllib.request.urlopen(request, timeout=30) as response:
                    response.read()
                    if response.status >= 400:
                        raise RuntimeError(f"HTTP {response.status}")
                elapsed = (time.perf_counter() - started) * 1000
                with lock:
                    durations.append(elapsed)
            except Exception as exc:
                with lock:
                    errors.append(f"request={request_index}: {type(exc).__name__}: {exc}")

    threads = [threading.Thread(target=worker, args=(index,)) for index in range(args.concurrency)]
    started = time.perf_counter()
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    wall_ms = (time.perf_counter() - started) * 1000
    ordered = sorted(durations)
    percentile = lambda p: ordered[min(len(ordered) - 1, int(len(ordered) * p))] if ordered else None
    report = {"base_url": args.base_url, "requests": args.requests, "concurrency": args.concurrency, "completed": len(durations), "errors": len(errors), "error_rate": len(errors) / args.requests if args.requests else None, "p50_ms": percentile(0.50), "p95_ms": percentile(0.95), "p99_ms": percentile(0.99), "mean_ms": statistics.mean(durations) if durations else None, "wall_ms": wall_ms, "error_samples": errors[:10]}
    output = Path(args.out)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
