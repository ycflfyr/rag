from __future__ import annotations

import re
import hashlib
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

SUPPORTED_EXTENSIONS = {".txt", ".md", ".pdf", ".docx"}

@dataclass
class DocumentChunk:
    chunk_id: int
    chunk_uid: str
    text: str
    source: str
    path: str
    file_type: str
    metadata: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

def _read_file(path: Path) -> list[tuple[str, int | None]]:
    suffix = path.suffix.lower()
    if suffix in {".txt", ".md"}:
        return [(path.read_text(encoding="utf-8"), None)]
    if suffix == ".pdf":
        from pypdf import PdfReader
        pages = []
        for page_number, page in enumerate(PdfReader(str(path)).pages, start=1):
            try:
                text = page.extract_text(extraction_mode="layout") or ""
            except TypeError:  # Compatibility with older pypdf versions.
                text = page.extract_text() or ""
            pages.append((text, page_number))
        return pages
    if suffix == ".docx":
        from docx import Document
        from docx.table import Table
        from docx.text.paragraph import Paragraph

        document = Document(str(path))
        blocks = []
        # Iterate the body XML to preserve paragraph/table order. Reading only
        # document.paragraphs silently dropped policies stored in Word tables.
        for child in document.element.body.iterchildren():
            if child.tag.endswith("}p"):
                text = Paragraph(child, document).text.strip()
                if text:
                    blocks.append(text)
            elif child.tag.endswith("}tbl"):
                table = Table(child, document)
                for row in table.rows:
                    cells = [re.sub(r"\s+", " ", cell.text).strip() for cell in row.cells]
                    if any(cells):
                        blocks.append(" | ".join(cells))
        for section_index, section in enumerate(document.sections, 1):
            for label, part in (("页眉", section.header), ("页脚", section.footer)):
                text = "\n".join(paragraph.text.strip() for paragraph in part.paragraphs if paragraph.text.strip())
                if text:
                    blocks.append(f"[{label} {section_index}]\n{text}")
        return [("\n".join(blocks), None)]
    raise ValueError(f"暂不支持的文件类型: {path.suffix}")

def _normalize(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]+", " ", text)).strip()

def chunk_text(text: str, chunk_size: int = 800, overlap: int = 120) -> list[str]:
    text = _normalize(text)
    if not text:
        return []
    if chunk_size <= 0 or overlap < 0 or overlap >= chunk_size:
        raise ValueError("必须满足 chunk_size > overlap >= 0")
    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = min(len(text), start + chunk_size)
        if end < len(text):
            boundary = max(text.rfind("\n", start, end), text.rfind("。", start, end), text.rfind(".", start, end))
            if boundary > start + chunk_size // 2:
                end = boundary + 1
        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return chunks

def load_directory(directory: Path, chunk_size: int = 800, overlap: int = 120) -> list[DocumentChunk]:
    chunks: list[DocumentChunk] = []
    for path in sorted(directory.rglob("*")):
        if not path.is_file() or path.is_symlink() or path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            continue
        chunks.extend(load_document(directory, path, chunk_size, overlap, len(chunks)))
    return chunks


def load_document(directory: Path, path: Path, chunk_size: int, overlap: int, first_id: int = 0, logical_path: str | None = None) -> list[DocumentChunk]:
    chunks: list[DocumentChunk] = []
    if path.is_file():
        relative_path = logical_path or path.relative_to(directory).as_posix()
        document_uid = hashlib.sha256(relative_path.encode("utf-8")).hexdigest()[:16]
        chunk_index = 0
        char_offset = 0
        for page_text, page_number in _read_file(path):
            normalized = _normalize(page_text)
            if not normalized:
                continue
            pieces = chunk_text(normalized, chunk_size, overlap)
            search_from = 0
            for piece in pieces:
                local_start = normalized.find(piece, search_from)
                if local_start < 0:
                    local_start = search_from
                local_end = local_start + len(piece)
                search_from = max(local_start + 1, local_end - overlap)
                start_offset = char_offset + local_start
                end_offset = char_offset + local_end
                chunk_uid = hashlib.sha256(
                    f"{document_uid}:{start_offset}:{end_offset}:{piece}".encode("utf-8")
                ).hexdigest()[:24]
                chunks.append(DocumentChunk(
                    chunk_id=first_id + len(chunks),
                    chunk_uid=chunk_uid,
                    text=piece,
                    source=Path(relative_path).name,
                    path=relative_path,
                    file_type=path.suffix.lower().lstrip("."),
                    metadata={
                        "document_uid": document_uid,
                        "title": path.stem,
                        "chunk_index": chunk_index,
                        "page_start": page_number,
                        "page_end": page_number,
                        "char_start": start_offset,
                        "char_end": end_offset,
                    },
                ))
                chunk_index += 1
            char_offset += len(normalized) + 1
    return chunks
