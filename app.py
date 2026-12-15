from __future__ import annotations

from contextlib import asynccontextmanager
import json
import logging
from pathlib import Path
import time
import uuid

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from rag_system.config import settings
from rag_system.service import KnowledgeBaseService

service = KnowledgeBaseService()
logger = logging.getLogger("rag.api")

@asynccontextmanager
async def lifespan(_: FastAPI):
    service.ensure_loaded()
    yield

app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")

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

@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(Path(__file__).parent / "static" / "index.html")

@app.get("/api/health")
def health() -> dict:
    service.ensure_loaded()
    return {"status": "ok", "knowledge_base": service.last_build}

@app.get("/api/documents")
def documents() -> dict:
    return {"documents": service.list_documents()}

@app.post("/api/documents/import")
async def import_document(file: UploadFile = File(...)) -> dict:
    try:
        target = service.add_uploaded_file(file.filename or "uploaded.txt", await file.read())
        return {"message": "文档导入成功，请重建知识库", "file": target.name}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@app.post("/api/knowledge/rebuild")
def rebuild() -> dict:
    try:
        return {"message": "知识库构建完成", **service.rebuild()}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"构建失败: {exc}") from exc

@app.post("/api/ask")
def ask(payload: AskRequest, request: Request) -> dict:
    return service.ask(payload.question, payload.top_k, request.state.request_id)
