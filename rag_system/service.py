from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Any

from .config import Settings, settings
from .ingestion import load_directory
from .llm import LLMError, OpenAICompatibleProvider, validate_llm_answer
from .qa import REFUSAL, extractive_answer
from .ranking import LexicalRanking
from .retriever import TfidfRetriever

class KnowledgeBaseService:
    def __init__(self, config: Settings = settings, llm_provider: Any = None):
        self.config = config
        if config.retrieval_strategy not in {"tfidf", "hybrid", "rerank", "hybrid_rerank"}:
            raise ValueError("Unsupported RETRIEVAL_STRATEGY")
        self._ranking = None
        self.retriever: TfidfRetriever | None = None
        self.last_build: dict[str, Any] = {}
        self.llm_provider = llm_provider
        if self.llm_provider is None and config.llm_enabled and config.llm_api_key:
            self.llm_provider = OpenAICompatibleProvider(
                api_key=config.llm_api_key,
                base_url=config.llm_base_url,
                model=config.llm_model,
                timeout_seconds=config.llm_timeout_seconds,
                max_retries=config.llm_max_retries,
            )

    def rebuild(self) -> dict[str, Any]:
        chunks = load_directory(self.config.docs_dir, self.config.chunk_size, self.config.chunk_overlap)
        retriever = TfidfRetriever()
        retriever.build(chunks)
        retriever.save(self.config.index_path)
        self.retriever = retriever
        self.last_build = {"documents": len({chunk.source for chunk in chunks}), "chunks": len(chunks), "index_path": str(self.config.index_path)}
        return self.last_build

    def ensure_loaded(self) -> None:
        if self.retriever is not None:
            return
        if self.config.index_path.exists():
            try:
                retriever = TfidfRetriever.load(self.config.index_path)
                if any(not getattr(chunk, "chunk_uid", None) for chunk in retriever.chunks):
                    raise ValueError("index predates stable chunk IDs")
                self.retriever = retriever
            except (AttributeError, KeyError, TypeError, ValueError):
                self.rebuild()
                return
            self.last_build = {"documents": len({chunk.source for chunk in self.retriever.chunks}), "chunks": len(self.retriever.chunks), "index_path": str(self.config.index_path)}
        else:
            self.rebuild()

    def candidates(self, question: str, top_k: int) -> list[dict[str, Any]]:
        self.ensure_loaded()
        retriever = self.retriever
        assert retriever is not None
        strategy = self.config.retrieval_strategy
        if strategy == "tfidf":
            return retriever.search(question, top_k)
        # Build once per index snapshot, including after a rebuild.
        cached = self._ranking
        if cached is None or cached[0] is not retriever:
            cached = (retriever, LexicalRanking(retriever.chunks))
            self._ranking = cached
        ranking = cached[1]
        results = retriever.search(question, max(top_k, 20))
        if strategy.startswith("hybrid"):
            scores = ranking.bm25(question)
            by_index = {item["chunk_id"]: item for item in results}
            for index in sorted(range(len(scores)), key=scores.__getitem__, reverse=True)[:20]:
                if scores[index] > 0 and index not in by_index:
                    by_index[index] = {"score": 0.0, **asdict(retriever.chunks[index])}
            results = list(by_index.values())
            for item in results:
                item["score"] += 0.02 * scores[item["chunk_id"]]
        if strategy.endswith("rerank"):
            for item in results:
                item["score"] += 0.12 * ranking.sentence_match(question, item["chunk_id"])
        return sorted(results, key=lambda item: item["score"], reverse=True)[:top_k]

    def ask(self, question: str, top_k: int | None = None, request_id: str = "") -> dict[str, Any]:
        results = self.candidates(question, top_k or self.config.top_k)
        results = [result for result in results if result["score"] >= self.config.min_score]
        if not results:
            return {"question": question, "answer": REFUSAL, "claims": [], "citations": [], "sources": [], "generation_mode": "refusal", "request_id": request_id}

        mode = "extractive"
        error_type = None
        provider_metrics = None
        answer, claims = extractive_answer(results)
        if self.llm_provider is not None:
            try:
                payload = self.llm_provider.answer(question, results, request_id)
                provider_metrics = payload.get("_provider_metrics")
                answer, claims = validate_llm_answer(payload, results)
                mode = "llm" if claims else "refusal"
            except LLMError as exc:
                error_type = type(exc).__name__
                mode = "fallback"
                provider_metrics = provider_metrics or exc.metrics

        evidence_by_id = {item["chunk_uid"]: item for item in results}
        cited_ids = list(dict.fromkeys(cid for claim in claims for cid in claim["citation_ids"]))
        citations = []
        for citation_id in cited_ids:
            item = evidence_by_id[citation_id]
            citations.append({
                "citation_id": citation_id,
                "source": item["source"],
                "path": item["path"],
                "chunk_id": item["chunk_id"],
                "metadata": item["metadata"],
                "excerpt": item["text"][:500],
            })
        sources = [{
            "source": item["source"],
            "path": item["path"],
            "chunk_id": item["chunk_id"],
            "chunk_uid": item["chunk_uid"],
            "score": round(item["score"], 4),
            "metadata": item["metadata"],
            "excerpt": item["text"][:500],
        } for item in results]
        response = {"question": question, "answer": answer, "claims": claims, "citations": citations, "sources": sources, "generation_mode": mode, "request_id": request_id}
        if error_type:
            response["fallback_reason"] = error_type
        if provider_metrics:
            response["provider_metrics"] = provider_metrics
        return response

    def list_documents(self) -> list[dict[str, Any]]:
        self.config.ensure_dirs()
        return [{"name": path.name, "type": path.suffix.lower().lstrip("."), "size": path.stat().st_size} for path in sorted(self.config.docs_dir.rglob("*")) if path.is_file()]

    def add_uploaded_file(self, filename: str, content: bytes) -> Path:
        safe_name = Path(filename).name
        if not safe_name or Path(safe_name).suffix.lower() not in {".txt", ".md", ".pdf", ".docx"}:
            raise ValueError("仅支持 .txt、.md、.pdf、.docx 文件")
        target = self.config.docs_dir / safe_name
        target.write_bytes(content)
        return target
