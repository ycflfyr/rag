from __future__ import annotations

from contextlib import asynccontextmanager
import json
import logging
from pathlib import Path
import time
import uuid

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from rag_system.config import settings
from rag_system.documents import DuplicateDocument
from rag_system.sessions import SessionConflict, Sessions
from rag_system.streaming import stream_answer
from rag_system.service import DocumentVersionConflict, KnowledgeBaseService
from rag_system.auth import AuthManager, AuthenticationError, AuthorizationError, Principal

service = KnowledgeBaseService()
logger = logging.getLogger("rag.api")
auth = AuthManager(settings.auth_enabled, settings.auth_secret, settings.auth_users, settings.auth_token_ttl_seconds)

@asynccontextmanager
async def lifespan(_: FastAPI):
    service.ensure_loaded()
    await run_in_threadpool(session_store().initialize)
    yield


def session_store() -> Sessions:
    return Sessions(service.config.index_path.with_suffix(".sessions.sqlite3"))

app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)
frontend_dist = Path(__file__).resolve().parent / "frontend" / "dist"
if (frontend_dist / "assets").is_dir():
    app.mount("/ui/assets", StaticFiles(directory=frontend_dist / "assets"), name="workspace_assets")

@app.middleware("http")
async def request_trace(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID", "")[:100] or str(uuid.uuid4())
    request.state.request_id = request_id
    started = time.perf_counter()
    status_code = 500
    try:
        response = await call_next(request)
        status_code = response.status_code
        response.headers["X-Request-ID"] = request_id
        return response
    finally:
        logger.info(json.dumps({
            "event": "http_request",
            "request_id": request_id,
            "method": request.method,
            "path": request.url.path,
            "status_code": status_code,
            "duration_ms": round((time.perf_counter() - started) * 1000, 3),
        }))

class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    top_k: int | None = Field(default=None, ge=1, le=10)


class RetrievalRequest(AskRequest):
    min_score: float | None = Field(default=None, ge=0, le=10)


class TurnRequest(BaseModel):
    question: str | None = Field(default=None, min_length=1, max_length=2000)
    retry: str | None = Field(default=None, pattern="^[a-f0-9]{32}$")


class DocumentUpdateRequest(BaseModel):
    content: str
    expected_version: int = Field(ge=1)


class RestoreVersionRequest(BaseModel):
    expected_version: int = Field(ge=1)


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=200)


def current_principal(request: Request) -> Principal:
    if not auth.enabled:
        return Principal("local", "admin")
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        raise HTTPException(401, "需要登录后才能访问。", headers={"WWW-Authenticate": "Bearer"})
    try:
        return auth.verify(header[7:].strip())
    except AuthenticationError as exc:
        raise HTTPException(401, str(exc), headers={"WWW-Authenticate": "Bearer"}) from exc


def require_role(role: str):
    def dependency(principal: Principal = Depends(current_principal)):
        try:
            auth.require(principal, role)
        except AuthorizationError as exc:
            raise HTTPException(403, str(exc)) from exc
        return principal
    return dependency


@app.post("/api/auth/login")
def login(payload: LoginRequest):
    try:
        principal = auth.authenticate(payload.username, payload.password)
    except AuthenticationError as exc:
        raise HTTPException(401, str(exc)) from exc
    return {"access_token": auth.issue(principal), "token_type": "bearer", "user": {"username": principal.username, "role": principal.role}}


@app.get("/api/auth/me")
def auth_me(principal: Principal = Depends(current_principal)):
    return {"username": principal.username, "role": principal.role, "auth_enabled": auth.enabled}


@app.get("/api/sessions")
def sessions(_: Principal = Depends(require_role("viewer"))) -> dict:
    return {"sessions": session_store().list()}


@app.post("/api/sessions", status_code=201)
def create_session(_: Principal = Depends(require_role("viewer"))) -> dict:
    return session_store().create()


@app.get("/api/sessions/{identifier}")
def get_session(identifier: str, _: Principal = Depends(require_role("viewer"))) -> dict:
    try:
        return session_store().get(identifier)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.delete("/api/sessions/{identifier}", status_code=204)
def delete_session(identifier: str, _: Principal = Depends(require_role("editor"))) -> Response:
    try:
        session_store().delete(identifier)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except SessionConflict as exc:
        raise HTTPException(409, str(exc)) from exc
    return Response(status_code=204)


@app.post("/api/sessions/{identifier}/stream", response_class=StreamingResponse)
def stream_session(identifier: str, payload: TurnRequest, request: Request, _: Principal = Depends(require_role("viewer"))):
    question = (payload.question or "").strip()
    if bool(question) == bool(payload.retry):
        raise HTTPException(422, "请选择输入问题或重新生成一条消息。")
    store = session_store()
    try:
        turn, question, history = store.begin(identifier, question, payload.retry)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except SessionConflict as exc:
        raise HTTPException(409, str(exc)) from exc
    request_id = request.state.request_id
    return StreamingResponse(
        stream_answer(
            store, identifier, turn, question,
            lambda cancel_event: service.stream_answer(
                question, request_id=request_id, history=history, cancel_event=cancel_event,
            ),
        ),
        media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/sessions/{identifier}/turns/{turn}/stop")
def stop_turn(identifier: str, turn: str, _: Principal = Depends(require_role("viewer"))) -> dict:
    return {"interrupted": session_store().finish(identifier, turn, "interrupted")}


@app.get("/", include_in_schema=False)
@app.get("/ui/", include_in_schema=False)
def index() -> FileResponse:
    if not (frontend_dist / "index.html").is_file():
        raise HTTPException(503, "请先在 frontend 目录运行 npm ci 和 npm run build")
    return FileResponse(frontend_dist / "index.html")

@app.get("/api/health")
def health(_: Principal = Depends(require_role("viewer"))) -> dict:
    service.ensure_loaded()
    return {"status": "ok", "knowledge_base": service.last_build, "provider": service.model_status()}


@app.get("/api/knowledge/consistency")
def knowledge_consistency(_: Principal = Depends(require_role("viewer"))):
    return service.index_consistency()

@app.get("/api/documents")
def documents(_: Principal = Depends(require_role("viewer"))) -> dict:
    return {"documents": service.list_documents()}

@app.post("/api/documents/import")
async def import_document(file: UploadFile = File(...), _: Principal = Depends(require_role("editor"))) -> dict:
    try:
        target = await run_in_threadpool(service.add_uploaded_file, file.filename or "uploaded.txt", await file.read())
        return {"message": "文档导入成功，请重建知识库", "file": target.name}
    except DuplicateDocument as exc:
        raise HTTPException(409, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/documents/{document_id}")
def document_detail(document_id: str, _: Principal = Depends(require_role("viewer"))) -> dict:
    try:
        return service.document_detail(document_id)
    except FileNotFoundError as exc:
        raise HTTPException(404, "文档不存在。") from exc


@app.get("/api/documents/{document_id}/versions")
def document_versions(document_id: str, _: Principal = Depends(require_role("viewer"))) -> dict:
    try:
        return {"versions": service.document_versions(document_id)}
    except FileNotFoundError as exc:
        raise HTTPException(404, "文档不存在。") from exc


@app.post("/api/documents/{document_id}/versions/{version}/restore")
def restore_document_version(document_id: str, version: int, payload: RestoreVersionRequest,
                             _: Principal = Depends(require_role("editor"))):
    try:
        return service.restore_document_version(document_id, version, payload.expected_version)
    except FileNotFoundError as exc:
        raise HTTPException(404, "文档不存在。") from exc
    except DocumentVersionConflict as exc:
        raise HTTPException(409, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        logger.error("document_restore_failed error_type=%s", type(exc).__name__)
        raise HTTPException(500, "历史版本恢复失败，当前文档和索引已保留。") from exc


@app.get("/api/documents/{document_id}/preview")
def document_preview(document_id: str, _: Principal = Depends(require_role("viewer"))):
    try:
        path = service._find_document(document_id)
    except FileNotFoundError as exc:
        raise HTTPException(404, "文档不存在。") from exc
    if path.suffix.lower() != ".pdf":
        raise HTTPException(415, "仅 PDF 使用原始页面预览；其他格式请查看解析文本。")
    return FileResponse(path, media_type="application/pdf", filename=path.name, content_disposition_type="inline")


@app.put("/api/documents/{document_id}")
def update_document(document_id: str, payload: DocumentUpdateRequest, _: Principal = Depends(require_role("editor"))):
    try:
        return service.update_document(document_id, payload.content.encode("utf-8"), payload.expected_version)
    except FileNotFoundError as exc:
        raise HTTPException(404, "文档不存在。") from exc
    except DocumentVersionConflict as exc:
        raise HTTPException(409, str(exc)) from exc
    except DuplicateDocument as exc:
        raise HTTPException(409, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        logger.error("document_update_failed error_type=%s", type(exc).__name__)
        raise HTTPException(500, "保存或索引失败，旧文档和索引已保留。") from exc


@app.post("/api/documents/{document_id}/version")
async def upload_document_version(document_id: str, file: UploadFile = File(...), expected_version: int = Form(..., ge=1), _: Principal = Depends(require_role("editor"))):
    try:
        target = service._find_document(document_id)
        if Path(file.filename or "").suffix.lower() != target.suffix.lower():
            raise ValueError("新版本必须与原文档使用相同文件格式。")
        return service.update_document(document_id, await file.read(), expected_version, upload_version=True)
    except FileNotFoundError as exc:
        raise HTTPException(404, "文档不存在。") from exc
    except DocumentVersionConflict as exc:
        raise HTTPException(409, str(exc)) from exc
    except DuplicateDocument as exc:
        raise HTTPException(409, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        logger.error("document_version_upload_failed error_type=%s", type(exc).__name__)
        raise HTTPException(500, "新版本解析或索引失败，旧版本已保留。") from exc


@app.delete("/api/documents/{document_id}")
def delete_document(document_id: str, _: Principal = Depends(require_role("editor"))) -> dict:
    try:
        return service.delete_document(document_id)
    except FileNotFoundError as exc:
        raise HTTPException(404, "文档不存在。") from exc
    except Exception as exc:
        logger.error("document_delete_failed error_type=%s", type(exc).__name__)
        raise HTTPException(500, "删除失败，请刷新文档列表核对状态。") from exc

@app.post("/api/knowledge/rebuild")
def rebuild(_: Principal = Depends(require_role("editor"))) -> dict:
    try:
        return {"message": "知识库构建完成", **service.rebuild()}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"构建失败: {exc}") from exc

@app.post("/api/ask")
def ask(payload: AskRequest, request: Request, _: Principal = Depends(require_role("viewer"))) -> dict:
    return service.ask(payload.question, payload.top_k, request.state.request_id)


@app.post("/api/retrieval")
def retrieval(payload: RetrievalRequest, _: Principal = Depends(require_role("viewer"))) -> dict:
    started = time.perf_counter()
    threshold = service.config.min_score if payload.min_score is None else payload.min_score
    limit = payload.top_k or service.config.top_k
    sources = [
        {"source": hit["source"], "chunk_uid": hit["chunk_uid"], "path": hit["path"], "metadata": hit["metadata"],
         "score": round(hit["score"], 6), "excerpt": hit["text"], "rank": rank, "accepted": hit["score"] >= threshold}
        for rank, hit in enumerate(service.candidates(payload.question, limit), 1)
    ]
    return {"sources": sources, "strategy": service.config.retrieval_strategy, "top_k": limit,
            "min_score": threshold, "elapsed_ms": round((time.perf_counter() - started) * 1000, 3)}
