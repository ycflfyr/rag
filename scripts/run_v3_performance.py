"""Run a single provider mode through a loopback Uvicorn server."""
import argparse
import json
import math
import socket
import sys
import time
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from threading import Thread

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import uvicorn
import app as api
from rag_system.config import settings
from rag_system.service import KnowledgeBaseService


class MockProvider:
    def answer(self, question, evidence, request_id):
        hit = evidence[0]
        return {"answer": hit["text"], "claims": [{"text": hit["text"], "citation_ids": [hit["chunk_uid"]]}]}


def percentiles(values):
    values = sorted(values)
    return {f"p{p}_ms": values[math.ceil(len(values) * p / 100) - 1] if values else None
            for p in (50, 95, 99)}


def run(args):
    online = args.mode == "real"
    config = replace(settings, llm_enabled=online, docs_dir=ROOT / "data/documents")
    report = {"mode": args.mode, "status": "completed", "requests": args.requests,
              "concurrency": args.concurrency, "retrieval_strategy": config.retrieval_strategy,
              "min_score": config.min_score, "top_k": 5, "model": config.llm_model if online else None,
              "model_timeout_seconds": config.llm_timeout_seconds if online else None,
              "max_retries": config.llm_max_retries if online else None,
              "rates_usd_per_million": {"input": args.input_rate, "output": args.output_rate} if online else None}
    if online and not config.llm_api_key:
        return {**report, "status": "blocked", "reason": "Missing LLM_API_KEY or OPENAI_API_KEY",
                "attempted_requests": 0, "success_rate": None, **percentiles([]),
                "provider_latency": percentiles([]), "tokens": None, "cost_usd": None,
                "retries": None, "timeouts": None, "rows": []}

    import tempfile

    with tempfile.TemporaryDirectory() as work, socket.socket() as listener:
        config = replace(config, index_path=Path(work) / "index.pkl")
        api.service = KnowledgeBaseService(config, MockProvider() if args.mode == "mock" else None)
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(api.app, log_level="warning", access_log=False))
        thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 15
            while not server.started and thread.is_alive() and time.monotonic() < deadline:
                time.sleep(0.02)
            if not server.started:
                raise RuntimeError("Benchmark HTTP server failed to start")
            dataset = json.loads((ROOT / "tests/data/rag_baseline.json").read_bytes())
            questions = [item for item in dataset if item["id"] in {"q001", "q008", "q015", "q022"}]
            expected_mode = "extractive" if args.mode == "extractive" else "llm"

            def request_one(index):
                item = questions[index % len(questions)]
                request = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/ask",
                    json.dumps({"question": item["question"], "top_k": 5}).encode(),
                    headers={"Content-Type": "application/json", "X-Request-ID": f"v3-{args.mode}-{index}"},
                )
                started = time.perf_counter()
                row = {"index": index, "case": item["id"], "success": False}
                try:
                    with urllib.request.urlopen(request, timeout=args.http_timeout) as response:
                        body = json.load(response)
                        row["http_status"] = response.status
                    ids = {source["chunk_uid"] for source in body["sources"]}
                    citations = body["citations"]
                    row.update(generation_mode=body["generation_mode"], provider=body.get("provider_metrics"),
                               citation_ids_valid=bool(citations) and all(c["citation_id"] in ids for c in citations),
                               answer_keyword_ok=item["expected_keyword"] in body["answer"])
                    row["success"] = row["generation_mode"] == expected_mode and row["citation_ids_valid"]
                except Exception as exc:
                    row.update(error_type=type(exc).__name__, http_status=getattr(exc, "code", None))
                row["elapsed_ms"] = round((time.perf_counter() - started) * 1000, 3)
                return row

            with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
                rows = list(pool.map(request_one, range(args.requests)))
        finally:
            server.should_exit = True
            thread.join()
    provider = [row["provider"] for row in rows if row.get("provider")]
    usage_fields = ("prompt_tokens", "completion_tokens", "total_tokens")
    tokens = {}
    for key in usage_fields:
        values = [event["usage"][key] for event in provider if event["usage"] and key in event["usage"]]
        tokens[key] = sum(values) if values else None
    complete = len(provider) == args.requests and all(
        event["usage"] and all(key in event["usage"] for key in usage_fields)
        and event["attempts"] == 1 for event in provider
    )
    cost = None
    if online and complete and args.input_rate is not None and args.output_rate is not None:
        cost = (tokens["prompt_tokens"] * args.input_rate + tokens["completion_tokens"] * args.output_rate) / 1e6
    return {
        **report, "attempted_requests": len(rows), "success_rate": sum(row["success"] for row in rows) / len(rows),
        **percentiles([row["elapsed_ms"] for row in rows]),
        "provider_latency": percentiles([event["elapsed_ms"] for event in provider]),
        "generation_modes": dict(Counter(row.get("generation_mode", "http_error") for row in rows)),
        "tokens": tokens if online else None, "cost_usd": cost if online else 0,
        "usage_complete": complete if online else None,
        "provider_metrics_rows": len(provider),
        "retries": sum(event["retries"] for event in provider),
        "timeouts": sum(event["timeouts"] for event in provider),
        "rows": rows,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("extractive", "mock", "real"))
    parser.add_argument("--requests", type=int, default=100)
    parser.add_argument("--concurrency", type=int, default=10)
    parser.add_argument("--http-timeout", type=float, default=90)
    parser.add_argument("--input-rate", type=float, help="USD per million input tokens")
    parser.add_argument("--output-rate", type=float, help="USD per million output tokens")
    parser.add_argument("--out", type=Path, help="Write to a separate artifact for this run")
    args = parser.parse_args()
    if min(args.requests, args.concurrency, args.http_timeout) <= 0:
        parser.error("Requests, concurrency and HTTP timeout must be positive")
    if any(rate is not None and (not math.isfinite(rate) or rate < 0)
           for rate in (args.input_rate, args.output_rate)):
        parser.error("Rates must be finite and non-negative")
    report = run(args)
    path = args.out or ROOT / f"tests/results/performance_v3_{args.mode}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key != "rows"}, indent=2))
    if report["status"] == "blocked":
        return 2
    return int(report["success_rate"] < 0.99)


if __name__ == "__main__":
    raise SystemExit(main())
