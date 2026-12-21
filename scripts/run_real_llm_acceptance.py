"""Run a deliberately explicit, billable live-provider smoke test."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from dataclasses import replace
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from rag_system.config import settings
from rag_system.llm import LLMError
from rag_system.service import KnowledgeBaseService


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--confirm-billable", action="store_true", help="explicitly allow live API calls")
    parser.add_argument("--question", default="年假需要提前多久申请？")
    parser.add_argument("--expected-phrase", default="3 个工作日")
    parser.add_argument("--out", type=Path, default=ROOT / "tests/results/real_llm_acceptance.json")
    args = parser.parse_args()
    if not settings.llm_api_key:
        print("BLOCKED: LLM_API_KEY/OPENAI_API_KEY is not configured; no model call was made.")
        return 2
    if not args.confirm_billable:
        print("BLOCKED: pass --confirm-billable to authorize a live provider request.")
        return 2

    service = KnowledgeBaseService(replace(settings, llm_enabled=True))
    started = time.perf_counter()
    record = {
        "mode": "live_provider", "model": settings.llm_model,
        "base_url_host": urlsplit(settings.llm_base_url).hostname,
        "question_sha256": hashlib.sha256(args.question.encode()).hexdigest(),
        "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    try:
        result = service.ask(args.question, request_id="live-acceptance")
        record.update({"status": result["answer_status"], "generation_mode": result["generation_mode"],
                       "elapsed_ms": round((time.perf_counter() - started) * 1000, 3),
                       "citation_count": len(result["citations"]),
                       "citation_ids_valid": all(c["citation_id"] in {s["chunk_uid"] for s in result["sources"]}
                                                  for c in result["citations"]),
                       "provider_metrics": result.get("provider_metrics"),
                       "model_generation_verified": result["generation_mode"] == "llm",
                       "expected_phrase_present": args.expected_phrase in result["answer"] if args.expected_phrase else None})
    except LLMError as error:
        record.update({"status": "provider_error", "error_type": error.code,
                       "elapsed_ms": round((time.perf_counter() - started) * 1000, 3),
                       "provider_metrics": error.metrics})
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(record, ensure_ascii=False, indent=2))
    return 0 if record.get("model_generation_verified") and record.get("citation_count", 0) > 0 and \
        record.get("citation_ids_valid") and record.get("expected_phrase_present") is not False else 1


if __name__ == "__main__":
    raise SystemExit(main())
