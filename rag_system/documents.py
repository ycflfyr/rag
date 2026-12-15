"""Filesystem document lifecycle and index reconciliation."""
from hashlib import sha256
from pathlib import Path

from .ingestion import SUPPORTED_EXTENSIONS, load_document


class DuplicateDocument(ValueError):
    pass


def digest(path):
    with path.open("rb") as source:
        from hashlib import file_digest
        return file_digest(source, "sha256").hexdigest()


def document_id(relative):
    return sha256(relative.encode("utf-8")).hexdigest()[:16]


def files(root):
    return sorted(path for path in root.rglob("*") if path.is_file() and not path.is_symlink()
                  and path.suffix.lower() in SUPPORTED_EXTENSIONS and path.resolve().is_relative_to(root.resolve())
                  and not any(part.startswith(".") for part in path.relative_to(root).parts))


def parse(config, path, first_id=0, logical_path=None):
    try:
        chunks = load_document(config.docs_dir, path, config.chunk_size, config.chunk_overlap, first_id, logical_path)
    except UnicodeDecodeError:
        return [], "文本编码无效，请使用 UTF-8。"
    except Exception as error:
        return [], "无法解析文档（" + type(error).__name__ + "），请检查格式、加密状态或文件完整性。"
    return chunks, None if chunks else "未发现可索引的文本。扫描版 PDF 需要先做 OCR。"


def describe(config, path, snapshot):
    relative = path.relative_to(config.docs_dir).as_posix()
    fingerprint = digest(path)
    chunks, error = parse(config, path)
    indexed = snapshot.get(relative) == fingerprint and not error
    return {
        "id": document_id(relative), "name": path.name, "path": relative,
        "type": path.suffix[1:].lower(), "size": path.stat().st_size,
        "parse_status": "failed" if error else "parsed", "parse_error": error,
        "index_status": "indexed" if indexed else "unindexed", "chunk_count": len(chunks),
    }, chunks
