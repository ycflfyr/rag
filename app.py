from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from rag_system.config import settings
from rag_system.service import KnowledgeBaseService

service = KnowledgeBaseService()

@asynccontextmanager
async def lifespan(_: FastAPI):
    service.ensure_loaded()
    yield

app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")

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
def ask(request: AskRequest) -> dict:
    return service.ask(request.question, request.top_k)
