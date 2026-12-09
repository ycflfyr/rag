from __future__ import annotations

import pickle
from dataclasses import asdict
from pathlib import Path
from typing import Any

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from .ingestion import DocumentChunk

class TfidfRetriever:
    def __init__(self, vectorizer: TfidfVectorizer | None = None, matrix: Any = None, chunks: list[DocumentChunk] | None = None):
        # Character n-grams work for Chinese without requiring a separate tokenizer.
        self.vectorizer = vectorizer or TfidfVectorizer(analyzer="char", ngram_range=(2, 4), sublinear_tf=True)
        self.matrix = matrix
        self.chunks = chunks or []

    def build(self, chunks: list[DocumentChunk]) -> None:
        self.chunks = chunks
        corpus = [chunk.text for chunk in chunks]
        self.matrix = self.vectorizer.fit_transform(corpus) if corpus else None

    def search(self, query: str, top_k: int = 4) -> list[dict[str, Any]]:
        if not query.strip() or self.matrix is None or not self.chunks:
            return []
        scores = cosine_similarity(self.vectorizer.transform([query]), self.matrix).ravel()
        results = []
        for idx in scores.argsort()[::-1][:top_k]:
            if scores[idx] <= 0:
                continue
            results.append({"score": float(scores[idx]), **asdict(self.chunks[int(idx)])})
        return results

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("wb") as fh:
            pickle.dump({"vectorizer": self.vectorizer, "matrix": self.matrix, "chunks": self.chunks}, fh)

    @classmethod
    def load(cls, path: Path) -> "TfidfRetriever":
        with path.open("rb") as fh:
            payload = pickle.load(fh)
        return cls(payload["vectorizer"], payload["matrix"], payload["chunks"])
