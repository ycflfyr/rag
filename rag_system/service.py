from __future__ import annotations

from pathlib import Path
from typing import Any

from .config import Settings, settings
from .ingestion import load_directory
from .qa import synthesize_answer
from .retriever import TfidfRetriever

class KnowledgeBaseService:
    def __init__(self, config: Settings = settings):
        self.config = config
        self.retriever: TfidfRetriever | None = None
        self.last_build: dict[str, Any] = {}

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
            self.retriever = TfidfRetriever.load(self.config.index_path)
            self.last_build = {"documents": len({chunk.source for chunk in self.retriever.chunks}), "chunks": len(self.retriever.chunks), "index_path": str(self.config.index_path)}
        else:
            self.rebuild()

    def ask(self, question: str, top_k: int | None = None) -> dict[str, Any]:
        self.ensure_loaded()
        results = self.retriever.search(question, top_k or self.config.top_k)  # type: ignore[union-attr]
        results = [result for result in results if result["score"] >= self.config.min_score]
        return {"question": question, "answer": synthesize_answer(question, results), "sources": [{"source": result["source"], "chunk_id": result["chunk_id"], "score": round(result["score"], 4), "excerpt": result["text"][:500]} for result in results]}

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
