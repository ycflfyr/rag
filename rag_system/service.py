from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timezone
import logging
import os
import pickle
import sqlite3
import threading
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock, RLock
from typing import Any

from .config import Settings, settings
from .documents import DuplicateDocument, describe, digest, document_id, files, parse
from .ingestion import SUPPORTED_EXTENSIONS
from .ingestion import _read_file
from .llm import LLMError, OpenAICompatibleProvider, context_window, validate_llm_answer
from .qa import REFUSAL, extractive_answer
from .ranking import LexicalRanking
from .retriever import TfidfRetriever

logger = logging.getLogger(__name__)

class DocumentVersionConflict(ValueError):
    pass

class KnowledgeBaseService:
    def __init__(self, config: Settings = settings, llm_provider: Any = None):
        self.config = config
        if config.retrieval_strategy not in {"tfidf", "hybrid", "rerank", "hybrid_rerank", "rrf", "rrf_rerank"}:
            raise ValueError("Unsupported RETRIEVAL_STRATEGY")
        self._ranking = None
        self.retriever: TfidfRetriever | None = None
        self.last_build: dict[str, Any] = {}
        self._model_state_lock = Lock()
        self._documents_lock = RLock()
        self._index_updating: set[str] = set()
        self._versions_path = config.index_path.with_suffix(".documents.sqlite3")
        self._last_model_call: dict[str, Any] | None = None
        self._last_model_error: dict[str, Any] | None = None
        self.llm_provider = llm_provider
        if self.llm_provider is None and config.llm_enabled and config.llm_api_key:
            self.llm_provider = OpenAICompatibleProvider(
                api_key=config.llm_api_key,
                base_url=config.llm_base_url,
                model=config.llm_model,
                timeout_seconds=config.llm_timeout_seconds,
                max_retries=config.llm_max_retries,
            )

    def rebuild(self, excluded: Path | None = None) -> dict[str, Any]:
        with self._documents_lock:
            return self._rebuild(excluded)

    def _rebuild(self, excluded: Path | None) -> dict[str, Any]:
        chunks = []
        manifest = {}
        errors = []
        for path in files(self.config.docs_dir):
            if path == excluded:
                continue
            relative = path.relative_to(self.config.docs_dir).as_posix()
            fingerprint = digest(path)
            parts, error = parse(self.config, path, len(chunks))
            if error:
                errors.append({"path": relative, "reason": error})
                continue
            if digest(path) != fingerprint:
                raise ValueError("构建期间文档发生变化，请重试。")
            manifest[relative] = fingerprint
            chunks.extend(parts)
        retriever = TfidfRetriever()
        retriever.build(chunks)
        retriever.manifest = manifest
        retriever.save(self.config.index_path)
        self.retriever = retriever
        self._ranking = None
        self.last_build = {"documents": len(manifest), "chunks": len(chunks), "index_path": str(self.config.index_path), "parse_errors": errors}
        return self.last_build

    def ensure_loaded(self) -> None:
        with self._documents_lock:
            self._ensure_loaded()

    def _ensure_loaded(self) -> None:
        if self.retriever is not None:
            return
        manifest = {}
        index_backup = self.config.index_path.with_name(self.config.index_path.name + ".backup")
        if index_backup.exists() and not self.config.index_path.exists():
            index_backup.replace(self.config.index_path)
        if self.config.index_path.exists():
            try:
                retriever = TfidfRetriever.load(self.config.index_path)
                manifest = retriever.manifest or {}
                self._recover_deletions(manifest)
                if any(not getattr(chunk, "chunk_uid", None) for chunk in retriever.chunks):
                    raise ValueError("index predates stable chunk IDs")
                current = {path.relative_to(self.config.docs_dir).as_posix(): digest(path)
                           for path in files(self.config.docs_dir)}
                if retriever.manifest is None or any(current.get(path) != signature for path, signature in retriever.manifest.items()):
                    raise ValueError("index contains deleted or changed documents")
                self.retriever = retriever
            except (AttributeError, KeyError, TypeError, ValueError, EOFError, pickle.UnpicklingError):
                self.rebuild()
                return
            self.last_build = {"documents": len({chunk.source for chunk in self.retriever.chunks}), "chunks": len(self.retriever.chunks), "index_path": str(self.config.index_path)}
            if index_backup.exists():
                try:
                    index_backup.unlink()
                except OSError:
                    logger.warning("index_backup_cleanup_pending")
        else:
            self.rebuild()

    def _recover_deletions(self, manifest) -> None:
        for staged in self.config.docs_dir.rglob(".*.deleting"):
            if not staged.is_file() or staged.is_symlink() or not staged.resolve().is_relative_to(self.config.docs_dir.resolve()):
                continue
            original = staged.with_name(staged.name[1:-len(".deleting")])
            relative = original.relative_to(self.config.docs_dir).as_posix()
            if relative in manifest and not original.exists():
                staged.rename(original)
            elif relative not in manifest:
                staged.unlink(missing_ok=True)
        for staged in self.config.docs_dir.rglob(".*.backup"):
            if not staged.is_file() or staged.is_symlink() or not staged.resolve().is_relative_to(self.config.docs_dir.resolve()):
                continue
            original = staged.with_name(staged.name[1:-len(".backup")])
            relative = original.relative_to(self.config.docs_dir).as_posix()
            if manifest.get(relative) == digest(staged):
                original.unlink(missing_ok=True)
                staged.replace(original)
            elif original.exists() and manifest.get(relative) == digest(original):
                staged.unlink(missing_ok=True)

    def candidates(self, question: str, top_k: int) -> list[dict[str, Any]]:
        with self._documents_lock:
            self.ensure_loaded()
            # External edits and deletions can happen outside the API. Never serve
            # evidence from a manifest whose source files no longer match it.
            manifest = self.retriever.manifest or {}
            disk = {path.relative_to(self.config.docs_dir).as_posix(): digest(path)
                    for path in files(self.config.docs_dir)}
            if any(disk.get(path) != signature for path, signature in manifest.items()):
                self._rebuild(None)
            retriever = self.retriever
            assert retriever is not None
            strategy = self.config.retrieval_strategy
            if strategy == "tfidf":
                return retriever.search(question, top_k)
            cached = self._ranking
            if cached is None or cached[0] is not retriever:
                cached = (retriever, LexicalRanking(retriever.chunks))
                self._ranking = cached
            ranking = cached[1]
            results = retriever.search(question, max(top_k, 20))
            if strategy.startswith("rrf"):
                tfidf_rank = {item["chunk_uid"]: rank for rank, item in enumerate(results, 1)}
                scores = ranking.bm25(question)
                lexical_order = sorted(range(len(scores)), key=scores.__getitem__, reverse=True)
                lexical_rank = {retriever.chunks[index].chunk_uid: rank
                                for rank, index in enumerate((index for index in lexical_order if scores[index] > 0), 1)}
                by_uid = {item["chunk_uid"]: item for item in results}
                chunk_by_uid = {chunk.chunk_uid: chunk for chunk in retriever.chunks}
                for uid in lexical_rank:
                    if uid not in by_uid:
                        by_uid[uid] = {"score": 0.0, **asdict(chunk_by_uid[uid])}
                results = []
                for uid, item in by_uid.items():
                    item["score"] = (1 / (60 + tfidf_rank[uid]) if uid in tfidf_rank else 0) + \
                        (1 / (60 + lexical_rank[uid]) if uid in lexical_rank else 0)
                    results.append(item)
            elif strategy.startswith("hybrid"):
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

    def model_status(self) -> dict[str, Any]:
        with self._model_state_lock:
            last_call = self._last_model_call
            last_error = self._last_model_error
        if self.llm_provider is None:
            state = "not_configured" if self.config.llm_enabled else "disabled"
        elif last_call is None:
            state = "unverified"
        else:
            state = "degraded" if last_call["error_type"] else "available"
        return {
            "state": state,
            "model": self.config.llm_model if isinstance(self.llm_provider, OpenAICompatibleProvider) else None,
            "last_call": last_call,
            "last_error": last_error,
        }

    def ask(
        self, question: str, top_k: int | None = None, request_id: str = "", *,
        history: list[dict[str, str]] | None = None,
    ) -> dict[str, Any]:
        results = self.candidates(question, top_k or self.config.top_k)
        results = [result for result in results if result["score"] >= self.config.min_score]
        if not results and history and len(question) <= 80 and question.startswith(("那", "它", "这个", "该", "还有", "上述")):
            previous = next((item["content"] for item in reversed(context_window(history)) if item["role"] == "user"), "")
            if previous:
                results = [item for item in self.candidates(previous + "\n" + question, top_k or self.config.top_k)
                           if item["score"] >= self.config.min_score]
        if not results:
            return {"question": question, "answer": REFUSAL, "claims": [], "citations": [], "sources": [], "generation_mode": "refusal", "request_id": request_id, "answer_status": "no_evidence"}

        mode = "extractive"
        error_type = None
        provider_metrics = None
        answer_status = "answered"
        model_error = None
        answer, claims = extractive_answer(results)
        if self.llm_provider is not None:
            try:
                if history and isinstance(self.llm_provider, OpenAICompatibleProvider):
                    payload = self.llm_provider.answer(question, results, request_id, history=history)
                else:
                    payload = self.llm_provider.answer(question, results, request_id)
                provider_metrics = payload.get("_provider_metrics")
                answer, claims = validate_llm_answer(payload, results)
                mode = "llm" if claims else "refusal"
                if not claims:
                    answer_status = "model_refusal"
            except LLMError as exc:
                error_type = type(exc).__name__
                mode = "fallback"
                provider_metrics = provider_metrics or exc.metrics
                answer_status = "model_fallback"
                model_error = exc.code
            observation = {
                "at": datetime.now(timezone.utc).isoformat(),
                "request_id": request_id,
                "error_type": model_error,
                "elapsed_ms": (provider_metrics or {}).get("elapsed_ms"),
                "usage": (provider_metrics or {}).get("usage"),
            }
            with self._model_state_lock:
                self._last_model_call = observation
                if model_error:
                    self._last_model_error = observation
            if model_error:
                logger.warning("model_fallback request_id=%s error_type=%s", request_id, model_error)
        elif self.config.llm_enabled:
            answer_status = "model_not_configured"

        return self._format_response(question, request_id, results, answer, claims, mode,
                                     answer_status, model_error, error_type, provider_metrics)

    def _format_response(self, question, request_id, results, answer, claims, mode,
                         answer_status="answered", model_error=None, error_type=None,
                         provider_metrics=None):
        evidence_by_id = {item["chunk_uid"]: item for item in results}
        cited_ids = list(dict.fromkeys(cid for claim in claims for cid in claim["citation_ids"]))
        citations = [{
            "citation_id": citation_id,
            "source": evidence_by_id[citation_id]["source"],
            "path": evidence_by_id[citation_id]["path"],
            "chunk_id": evidence_by_id[citation_id]["chunk_id"],
            "metadata": evidence_by_id[citation_id]["metadata"],
            "excerpt": evidence_by_id[citation_id]["text"][:500],
        } for citation_id in cited_ids]
        sources = [{
            "source": item["source"], "path": item["path"], "chunk_id": item["chunk_id"],
            "chunk_uid": item["chunk_uid"], "score": round(item["score"], 4),
            "metadata": item["metadata"], "excerpt": item["text"][:500],
        } for item in results]
        response = {"question": question, "answer": answer, "claims": claims,
                    "citations": citations, "sources": sources, "generation_mode": mode,
                    "request_id": request_id, "answer_status": answer_status}
        if model_error:
            response["model_error"] = model_error
        if error_type:
            response["fallback_reason"] = error_type
        if provider_metrics:
            response["provider_metrics"] = provider_metrics
        return response

    def stream_answer(self, question: str, top_k: int | None = None, request_id: str = "",
                      *, history: list[dict[str, str]] | None = None,
                      cancel_event: threading.Event | None = None):
        """Generate a response while forwarding validated provider deltas."""
        cancel_event = cancel_event or threading.Event()
        results = self.candidates(question, top_k or self.config.top_k)
        results = [result for result in results if result["score"] >= self.config.min_score]
        if not results:
            yield {"type": "final", "result": {
                "question": question, "answer": REFUSAL, "claims": [], "citations": [],
                "sources": [], "generation_mode": "refusal", "request_id": request_id,
                "answer_status": "no_evidence",
            }}
            return
        if cancel_event.is_set():
            raise LLMError("Generation cancelled", code="cancelled")
        provider = self.llm_provider
        if provider is None or not hasattr(provider, "stream_answer"):
            result = self.ask(question, top_k, request_id, history=history)
            for start in range(0, len(result["answer"]), 48):
                if cancel_event.is_set():
                    raise LLMError("Generation cancelled", code="cancelled")
                yield {"type": "delta", "text": result["answer"][start:start + 48]}
            yield {"type": "final", "result": result}
            return
        payload = None
        for item in provider.stream_answer(question, results, request_id, history=history, cancel_event=cancel_event):
            if cancel_event.is_set():
                raise LLMError("Generation cancelled", code="cancelled")
            if item.get("type") == "delta":
                yield item
            elif item.get("type") == "final":
                payload = item.get("payload")
        if not isinstance(payload, dict):
            raise LLMError("LLM stream ended without a structured response")
        provider_metrics = payload.get("_provider_metrics")
        answer, claims = validate_llm_answer(payload, results)
        mode = "llm" if claims else "refusal"
        status = "answered" if claims else "model_refusal"
        with self._model_state_lock:
            self._last_model_call = {
                "at": datetime.now(timezone.utc).isoformat(), "request_id": request_id,
                "error_type": None, "elapsed_ms": (provider_metrics or {}).get("elapsed_ms"),
                "usage": (provider_metrics or {}).get("usage"),
            }
        yield {"type": "final", "result": self._format_response(
            question, request_id, results, answer, claims, mode, status,
            provider_metrics=provider_metrics,
        )}

    def list_documents(self) -> list[dict[str, Any]]:
        with self._documents_lock:
            self.ensure_loaded()
            self._init_versions()
            documents = []
            for path in files(self.config.docs_dir):
                info = describe(self.config, path, self.retriever.manifest or {})[0]
                version = self._version_info(info["id"], path)
                info.update(version)
                if info["id"] in self._index_updating:
                    info["index_status"] = "updating"
                documents.append(info)
            return documents

    def _find_document(self, identifier: str) -> Path:
        for path in files(self.config.docs_dir):
            if document_id(path.relative_to(self.config.docs_dir).as_posix()) == identifier:
                return path
        raise FileNotFoundError("文档不存在。")

    def document_detail(self, identifier: str) -> dict[str, Any]:
        with self._documents_lock:
            self.ensure_loaded()
            path = self._find_document(identifier)
            info, chunks = describe(self.config, path, self.retriever.manifest or {})
            if info["index_status"] == "indexed":
                chunks = [part for part in self.retriever.chunks if part.path == info["path"]]
            self._init_versions()
            if info["parse_status"] == "failed":
                content = ""
            elif path.suffix.lower() in {".md", ".txt"}:
                content = path.read_text(encoding="utf-8")
            else:
                pages = _read_file(path)
                content = "\n\n".join(text for text, _ in pages)
            info.update(self._version_info(identifier, path))
            if identifier in self._index_updating:
                info["index_status"] = "updating"
            return {**info, "content": content, "chunks": [part.to_dict() for part in chunks]}

    def _init_versions(self):
        self._versions_path.parent.mkdir(parents=True, exist_ok=True)
        with self._version_db() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS document_versions (
                    document_id TEXT NOT NULL, version INTEGER NOT NULL,
                    content_hash TEXT NOT NULL, updated_at TEXT NOT NULL,
                    PRIMARY KEY(document_id, version)
                );
                CREATE TABLE IF NOT EXISTS pending_document_versions (
                    document_id TEXT PRIMARY KEY, path TEXT NOT NULL,
                    version INTEGER NOT NULL, content_hash TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS document_version_content (
                    document_id TEXT NOT NULL, version INTEGER NOT NULL,
                    content BLOB NOT NULL,
                    PRIMARY KEY(document_id, version)
                );
            """)
            pending = db.execute("SELECT document_id,path,version,content_hash,updated_at FROM pending_document_versions").fetchall()
            manifest = (self.retriever.manifest or {}) if self.retriever else {}
            for identifier, relative, version, signature, updated_at in pending:
                path = self.config.docs_dir / relative
                if path.is_file() and digest(path) == signature and manifest.get(relative) == signature:
                    db.execute("INSERT OR IGNORE INTO document_versions VALUES (?,?,?,?)",
                               (identifier, version, signature, updated_at))
                    db.execute("INSERT OR IGNORE INTO document_version_content VALUES (?,?,?)",
                               (identifier, version, path.read_bytes()))
                db.execute("DELETE FROM pending_document_versions WHERE document_id=?", (identifier,))
            for path in files(self.config.docs_dir):
                relative = path.relative_to(self.config.docs_dir).as_posix()
                identifier = document_id(relative)
                signature = digest(path)
                latest = db.execute("SELECT version,content_hash FROM document_versions WHERE document_id=? ORDER BY version DESC LIMIT 1", (identifier,)).fetchone()
                if latest is None:
                    db.execute("INSERT OR IGNORE INTO document_versions VALUES (?,1,?,?)",
                               (identifier, signature, datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat()))
                # Legacy databases may already have multiple version records but no
                # snapshots. Snapshot only the version whose hash matches disk; never
                # label today's content as an older historical version.
                snapshot_version = db.execute(
                    "SELECT version FROM document_versions WHERE document_id=? AND content_hash=?",
                    (identifier, signature),
                ).fetchone()
                if snapshot_version and db.execute(
                    "SELECT 1 FROM document_version_content WHERE document_id=? AND version=?",
                    (identifier, snapshot_version[0]),
                ).fetchone() is None:
                    db.execute("INSERT INTO document_version_content VALUES (?,?,?)",
                               (identifier, snapshot_version[0], path.read_bytes()))

    @contextmanager
    def _version_db(self):
        db = sqlite3.connect(self._versions_path, timeout=10)
        try:
            with db:
                yield db
        finally:
            db.close()

    def _version_info(self, identifier: str, path: Path):
        signature = digest(path)
        with self._version_db() as db:
            row = db.execute("SELECT version,content_hash,updated_at FROM document_versions WHERE document_id=? ORDER BY version DESC LIMIT 1", (identifier,)).fetchone()
            if not row or row[1] != signature:
                return {"version": row[0] if row else 1, "content_hash": signature,
                        "updated_at": datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat()}
            return {"version": row[0], "content_hash": row[1], "updated_at": row[2]}

    def document_versions(self, identifier: str):
        with self._documents_lock:
            path = self._find_document(identifier)
            self._init_versions()
            current = self._version_info(identifier, path)
            with self._version_db() as db:
                rows = db.execute("SELECT version,content_hash,updated_at FROM document_versions WHERE document_id=? ORDER BY version DESC", (identifier,)).fetchall()
            if not rows:
                rows = [(current["version"], current["content_hash"], current["updated_at"])]
            return [{"version": row[0], "content_hash": row[1], "updated_at": row[2], "current": row[0] == current["version"]} for row in rows]

    def update_document(self, identifier: str, content: bytes, expected_version: int, *, upload_version=False):
        with self._documents_lock:
            self.ensure_loaded()
            target = self._find_document(identifier)
            if target.suffix.lower() not in {".md", ".txt"} and not upload_version:
                raise ValueError("PDF 和 DOCX 请通过上传新版本更新。")
            self._init_versions()
            current_info = self._version_info(identifier, target)
            with self._version_db() as db:
                latest = db.execute("SELECT content_hash FROM document_versions WHERE document_id=? ORDER BY version DESC LIMIT 1", (identifier,)).fetchone()
            if latest and latest[0] != current_info["content_hash"]:
                raise DocumentVersionConflict("文档已在系统外发生变化，请先重新导入。")
            if current_info["version"] != expected_version:
                raise DocumentVersionConflict("文档已被其他操作更新，请重新加载后再保存。")
            signature = sha256(content).hexdigest()
            if signature == current_info["content_hash"]:
                return self.document_detail(identifier)
            if any(path != target and digest(path) == signature for path in files(self.config.docs_dir)):
                raise DuplicateDocument("知识库中已有相同内容。")
            if target.suffix.lower() in {".md", ".txt"}:
                try:
                    decoded = content.decode("utf-8")
                except UnicodeDecodeError as exc:
                    raise ValueError("文本编码无效，请使用 UTF-8。") from exc
                if not decoded.strip():
                    raise ValueError("文档内容不能为空。")
            self.config.docs_dir.mkdir(parents=True, exist_ok=True)
            staged_doc = target.with_name(f".{target.stem}.update{target.suffix}")
            backup_doc = target.with_name(f".{target.name}.backup")
            candidate_index = self.config.index_path.with_name(self.config.index_path.name + ".candidate")
            backup_index = self.config.index_path.with_name(self.config.index_path.name + ".backup")
            if any(path.exists() for path in (staged_doc, backup_doc, candidate_index, backup_index)):
                raise OSError("发现未完成的文档更新，请先检查临时文件。")
            self._index_updating.add(identifier)
            try:
                staged_doc.write_bytes(content)
                logical_path = target.relative_to(self.config.docs_dir).as_posix()
                parsed, parse_error = parse(self.config, staged_doc, 0, logical_path)
                if parse_error:
                    raise ValueError(parse_error)
                chunks = []
                manifest = {}
                errors = []
                for path in files(self.config.docs_dir):
                    if path == staged_doc:
                        continue
                    relative = path.relative_to(self.config.docs_dir).as_posix()
                    fingerprint = signature if path == target else digest(path)
                    parts, error = (parse(self.config, staged_doc, len(chunks), logical_path) if path == target
                                    else parse(self.config, path, len(chunks)))
                    if error:
                        errors.append({"path": relative, "reason": error})
                        continue
                    if path == target and digest(staged_doc) != signature:
                        raise ValueError("构建期间文档发生变化，请重试。")
                    manifest[relative] = fingerprint
                    chunks.extend(parts)
                retriever = TfidfRetriever()
                retriever.build(chunks)
                retriever.manifest = manifest
                retriever.save(candidate_index)
                if digest(target) != current_info["content_hash"]:
                    raise DocumentVersionConflict("原始文档在更新期间发生变化，请重新加载。")
                version = current_info["version"] + 1
                updated_at = datetime.now(timezone.utc).isoformat()
                with self._version_db() as db:
                    db.execute("INSERT OR IGNORE INTO document_version_content VALUES (?,?,?)",
                               (identifier, current_info["version"], target.read_bytes()))
                    db.execute("INSERT INTO pending_document_versions VALUES (?,?,?,?,?)",
                               (identifier, logical_path, version, signature, updated_at))
                target.replace(backup_doc)
                staged_doc.replace(target)
                if self.config.index_path.exists():
                    self.config.index_path.replace(backup_index)
                candidate_index.replace(self.config.index_path)
                with self._version_db() as db:
                    db.execute("INSERT INTO document_versions VALUES (?,?,?,?)", (identifier, version, signature, updated_at))
                    db.execute("INSERT OR REPLACE INTO document_version_content VALUES (?,?,?)", (identifier, version, content))
                    db.execute("DELETE FROM pending_document_versions WHERE document_id=?", (identifier,))
                self.retriever = retriever
                self._ranking = None
                self.last_build = {"documents": len(manifest), "chunks": len(chunks), "index_path": str(self.config.index_path), "parse_errors": errors}
            except Exception:
                candidate_index.unlink(missing_ok=True)
                if backup_doc.exists():
                    target.unlink(missing_ok=True)
                    backup_doc.replace(target)
                if backup_index.exists():
                    self.config.index_path.unlink(missing_ok=True)
                    backup_index.replace(self.config.index_path)
                with self._version_db() as db:
                    if 'version' in locals():
                        db.execute("DELETE FROM document_versions WHERE document_id=? AND version=? AND content_hash=?",
                                   (identifier, version, signature))
                    db.execute("DELETE FROM pending_document_versions WHERE document_id=?", (identifier,))
                    if 'version' in locals():
                        db.execute("DELETE FROM document_version_content WHERE document_id=? AND version=?", (identifier, version))
                raise
            finally:
                staged_doc.unlink(missing_ok=True)
                self._index_updating.discard(identifier)
            for leftover in (backup_doc, backup_index):
                try:
                    leftover.unlink(missing_ok=True)
                except OSError:
                    logger.warning("document_update_cleanup_pending path=%s", leftover.name)
            return self.document_detail(identifier)


    def delete_document(self, identifier: str) -> dict[str, Any]:
        with self._documents_lock:
            self.ensure_loaded()
            target = self._find_document(identifier)
            relative = target.relative_to(self.config.docs_dir).as_posix()
            if relative not in (self.retriever.manifest or {}):
                target.unlink()
                self._init_versions()
                with self._version_db() as db:
                    db.execute("DELETE FROM document_versions WHERE document_id=?", (identifier,))
                    db.execute("DELETE FROM document_version_content WHERE document_id=?", (identifier,))
                return self.last_build
            staged = target.with_name("." + target.name + ".deleting")
            if staged.exists():
                raise OSError("An earlier deletion requires recovery")
            target.rename(staged)
            try:
                summary = self.rebuild()
            except Exception:
                staged.rename(target)
                raise
            try:
                staged.unlink()
            except OSError:
                logger.warning("document_delete_cleanup_pending document_id=%s", identifier)
            self._init_versions()
            with self._version_db() as db:
                db.execute("DELETE FROM document_versions WHERE document_id=?", (identifier,))
                db.execute("DELETE FROM document_version_content WHERE document_id=?", (identifier,))
            return summary

    def add_uploaded_file(self, filename: str, content: bytes) -> Path:
        safe_name = Path(filename).name
        if not safe_name or safe_name.startswith(".") or Path(safe_name).suffix.lower() not in SUPPORTED_EXTENSIONS:
            raise ValueError("仅支持 .txt、.md、.pdf、.docx 文件")
        target = self.config.docs_dir / safe_name
        with self._documents_lock:
            signature = sha256(content).hexdigest()
            if target.exists() or target.is_symlink():
                raise DuplicateDocument("已有同名文档，请先删除旧版本或重命名。")
            if any(digest(path) == signature for path in files(self.config.docs_dir)):
                raise DuplicateDocument("知识库中已有相同内容。")
            with NamedTemporaryFile(dir=target.parent, prefix=".upload-", delete=False) as stream:
                staged = Path(stream.name)
                try:
                    stream.write(content)
                    stream.flush()
                    os.fsync(stream.fileno())
                    stream.close()
                    staged.rename(target)
                finally:
                    stream.close()
                    staged.unlink(missing_ok=True)
        return target

    def restore_document_version(self, identifier: str, version: int, expected_version: int):
        with self._documents_lock:
            target = self._find_document(identifier)
            self._init_versions()
            with self._version_db() as db:
                row = db.execute("SELECT content FROM document_version_content WHERE document_id=? AND version=?", (identifier, version)).fetchone()
            if not row:
                raise ValueError("该历史版本没有可恢复的内容快照。")
            return self.update_document(identifier, bytes(row[0]), expected_version, upload_version=target.suffix.lower() not in {".md", ".txt"})

    def index_consistency(self) -> dict[str, Any]:
        with self._documents_lock:
            self.ensure_loaded()
            manifest = self.retriever.manifest or {}
            current = {p.relative_to(self.config.docs_dir).as_posix(): digest(p) for p in files(self.config.docs_dir)}
            missing = sorted(set(manifest) - set(current))
            changed = sorted(path for path, signature in manifest.items() if current.get(path) != signature)
            unindexed = sorted(set(current) - set(manifest))
            return {"consistent": not (missing or changed or unindexed), "missing_from_disk": missing,
                    "changed_on_disk": changed, "unindexed_documents": unindexed,
                    "index_documents": len(manifest), "disk_documents": len(current),
                    "index_chunks": len(self.retriever.chunks)}
