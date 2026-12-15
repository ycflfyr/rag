from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the versioned RAG baseline evaluation set.")
    parser.add_argument("--dataset", default=str(ROOT / "tests" / "data" / "rag_baseline.json"))
    parser.add_argument("--out", default=str(ROOT / "tests" / "results" / "baseline.json"))
    args = parser.parse_args()
    try:
        from rag_system.service import KnowledgeBaseService
    except Exception as exc:
        print(f"BLOCKED: cannot import RAG service: {type(exc).__name__}: {exc}")
        return 2

    dataset = json.loads(Path(args.dataset).read_text(encoding="utf-8"))
    service = KnowledgeBaseService()
    rows = []
    for item in dataset:
        started = time.perf_counter()
        try:
            result = service.ask(item["question"], top_k=5)
            elapsed_ms = (time.perf_counter() - started) * 1000
            sources = [source["source"] for source in result["sources"]]
            max_score = max((source["score"] for source in result["sources"]), default=0.0)
            hit = any(source in item["expected_sources"] for source in sources) if item["answerable"] else False
            rank = next((index + 1 for index, source in enumerate(sources) if source in item["expected_sources"]), None)
            answer_keyword_ok = bool(item["expected_keyword"] and item["expected_keyword"] in result["answer"]) if item["answerable"] else False
            citation_ids = {citation["citation_id"] for citation in result["citations"]}
            cited_source_keyword_ok = bool(item["expected_keyword"] and any(
                item["expected_keyword"] in citation["excerpt"]
                for citation in result["citations"]
            )) if item["answerable"] else False
            citation_ids_valid = all(citation_id in {source["chunk_uid"] for source in result["sources"]} for citation_id in citation_ids)
            final_answer_correct = answer_keyword_ok and cited_source_keyword_ok and citation_ids_valid
            refused = "暂未找到足够相关" in result["answer"]
            rows.append({"id": item["id"], "hit_at_5": hit, "rank": rank, "answer_keyword_ok": answer_keyword_ok, "citation_ids_valid": citation_ids_valid, "cited_source_keyword_ok": cited_source_keyword_ok, "citations_returned": len(result["citations"]), "final_answer_correct": final_answer_correct, "refused": refused, "max_score": max_score, "elapsed_ms": round(elapsed_ms, 3), "sources": sources})
        except Exception as exc:
            rows.append({"id": item["id"], "error": f"{type(exc).__name__}: {exc}"})

    answerable = [row for row, item in zip(rows, dataset) if item["answerable"] and "error" not in row]
    no_answer = [row for row, item in zip(rows, dataset) if not item["answerable"] and "error" not in row]
    hits = sum(row["hit_at_5"] for row in answerable)
    mrr = sum((1 / row["rank"]) if row["rank"] else 0 for row in answerable)
    citation_cases = [row for row in answerable if row["citation_ids_valid"] and row["cited_source_keyword_ok"]]
    answer_correct = sum(row["final_answer_correct"] for row in answerable)
    refusal = sum(row["refused"] for row in no_answer)
    citation_coverage = len(citation_cases) / len(answerable) if answerable else None
    cases_with_citations = sum(row.get("citations_returned", 0) > 0 for row in answerable)
    report = {"dataset": str(Path(args.dataset).relative_to(ROOT)), "total": len(dataset), "answerable": len(answerable), "no_answer": len(no_answer), "recall_at_5": hits / len(answerable) if answerable else None, "mrr_at_5": mrr / len(answerable) if answerable else None, "citation_accuracy": len(citation_cases) / cases_with_citations if cases_with_citations else None, "citation_coverage": citation_coverage, "answer_correctness": answer_correct / len(answerable) if answerable else None, "no_answer_refusal_rate": refusal / len(no_answer) if no_answer else None, "rows": rows}
    output = Path(args.out)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({key: report[key] for key in ("total", "recall_at_5", "mrr_at_5", "citation_accuracy", "citation_coverage", "answer_correctness", "no_answer_refusal_rate")}, ensure_ascii=False, indent=2))
    return 0 if not any("error" in row for row in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
