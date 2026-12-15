"""Run the original 50 cases across fixed V3 retrieval configurations."""
import hashlib
import json
import sys
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from rag_system.config import settings
from rag_system.ingestion import load_directory
from rag_system.retriever import TfidfRetriever
from rag_system.service import KnowledgeBaseService


def evaluate(service, dataset):
    rows = []
    for item in dataset:
        query = item["question"]
        candidates = service.candidates(query, 5)
        result = service.ask(query, 5)
        expected = item["expected_sources"]
        keyword = item["expected_keyword"]
        rank = next((i for i, hit in enumerate(result["sources"], 1) if hit["source"] in expected), None)
        raw_rank = next((i for i, hit in enumerate(candidates, 1) if hit["source"] in expected), None)
        source_ids = {hit["chunk_uid"] for hit in result["sources"]}
        citations = result["citations"]
        support = bool(keyword and citations and all(
            c["citation_id"] in source_ids and c["source"] in expected and keyword in c["excerpt"]
            for c in citations
        ))
        refused = result["generation_mode"] == "refusal"
        rows.append({
            "id": item["id"], "answerable": item["answerable"],
            "rank": rank, "raw_rank": raw_rank, "refused": refused,
            "citation_count": len(citations), "citation_supported": support,
            "answer_correct": support and keyword in result["answer"],
            "candidates": [
                {"source": hit["source"], "score": round(hit["score"], 8),
                 "chunk_uid": hit["chunk_uid"], "contains_evidence": bool(keyword and keyword in hit["text"])}
                for hit in candidates
            ],
        })
    positives = [row for row in rows if row["answerable"]]
    negatives = [row for row in rows if not row["answerable"]]
    n = len(positives)
    supported = sum(row["citation_supported"] for row in positives)
    cited = sum(row["citation_count"] > 0 for row in positives)
    return {
        "metrics": {
            "recall_at_5": sum(bool(row["rank"]) for row in positives) / n,
            "mrr_at_5": sum(1 / row["rank"] for row in positives if row["rank"]) / n,
            "answer_correctness": sum(row["answer_correct"] for row in positives) / n,
            "citation_accuracy": supported / cited if cited else None,
            "citation_coverage": supported / n,
            "no_answer_refusal_rate": sum(row["refused"] for row in negatives) / len(negatives),
        },
        "rows": rows,
    }


def main():
    dataset_path = ROOT / "tests/data/rag_baseline.json"
    raw = dataset_path.read_bytes()
    dataset = json.loads(raw)
    corpus = ROOT / "data/documents"
    retriever = TfidfRetriever()
    retriever.build(load_directory(corpus, 800, 120))
    report = {
        "dataset": "tests/data/rag_baseline.json",
        "dataset_sha256": hashlib.sha256(raw).hexdigest(),
        "corpus": {file.name: hashlib.sha256(file.read_bytes()).hexdigest() for file in sorted(corpus.glob("*.md"))},
        "chunk_size": 800, "chunk_overlap": 120, "top_k": 5,
        "hybrid_bm25_weight": 0.02, "rerank_sentence_weight": 0.12,
        "experiments": [],
    }
    for strategy, thresholds in {
        "tfidf": [0.04, 0.07, 0.08, 0.09],
        "hybrid": [0.09, 0.10, 0.11, 0.12, 0.13],
        "rerank": [0.09, 0.10, 0.11, 0.12, 0.13],
        "hybrid_rerank": [0.09, 0.11, 0.13, 0.15, 0.17],
    }.items():
        for threshold in thresholds:
            service = KnowledgeBaseService(replace(
                settings, llm_enabled=False, retrieval_strategy=strategy, min_score=threshold,
            ))
            service.retriever = retriever
            run = evaluate(service, dataset)
            report["experiments"].append({"strategy": strategy, "threshold": threshold, **run})
            print(strategy, threshold, list(run["metrics"].values()))
    output = ROOT / "tests/results/retrieval_v3.json"
    output.write_text(json.dumps(report, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


if __name__ == "__main__":
    main()
