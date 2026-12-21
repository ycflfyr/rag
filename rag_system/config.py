from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent

try:
    from dotenv import load_dotenv
    load_dotenv(ROOT_DIR / ".env")
except ImportError:
    pass

# Read credentials after loading the project .env file. Reading them before
# load_dotenv silently left the configured provider unkeyed for local runs.
_MODEL_KEY = os.getenv("LLM_API_KEY", "").strip() or os.getenv("OPENAI_API_KEY", "").strip()

def _path_from_env(name: str, default: Path) -> Path:
    value = os.getenv(name)
    if not value:
        return default
    path = Path(value)
    return path if path.is_absolute() else ROOT_DIR / path

@dataclass(frozen=True)
class Settings:
    app_name: str = os.getenv("APP_NAME", "Enterprise Knowledge Base RAG")
    host: str = os.getenv("HOST", "127.0.0.1")
    port: int = int(os.getenv("PORT", "8000"))
    docs_dir: Path = _path_from_env("DOCS_DIR", ROOT_DIR / "data" / "documents")
    index_path: Path = _path_from_env("INDEX_PATH", ROOT_DIR / "data" / "index" / "index.pkl")
    top_k: int = int(os.getenv("TOP_K", "4"))
    min_score: float = float(os.getenv("MIN_SCORE", "0.09"))
    retrieval_strategy: str = os.getenv("RETRIEVAL_STRATEGY", "tfidf")
    chunk_size: int = int(os.getenv("CHUNK_SIZE", "800"))
    chunk_overlap: int = int(os.getenv("CHUNK_OVERLAP", "120"))
    llm_enabled: bool = os.getenv("LLM_ENABLED", "true").lower() in {"1", "true", "yes"}
    llm_api_key: str = field(default=_MODEL_KEY, repr=False)
    llm_base_url: str = os.getenv("LLM_BASE_URL", os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"))
    llm_model: str = os.getenv("LLM_MODEL", os.getenv("OPENAI_MODEL", "gpt-4o-mini"))
    llm_timeout_seconds: float = float(os.getenv("LLM_TIMEOUT_SECONDS", "20"))
    llm_max_retries: int = int(os.getenv("LLM_MAX_RETRIES", "2"))
    auth_enabled: bool = os.getenv("AUTH_ENABLED", "false").lower() in {"1", "true", "yes"}
    auth_secret: str = field(default=os.getenv("AUTH_SECRET", ""), repr=False)
    auth_users: str = field(default=os.getenv("AUTH_USERS", ""), repr=False)
    auth_token_ttl_seconds: int = int(os.getenv("AUTH_TOKEN_TTL_SECONDS", "28800"))

    def ensure_dirs(self) -> None:
        self.docs_dir.mkdir(parents=True, exist_ok=True)
        self.index_path.parent.mkdir(parents=True, exist_ok=True)

settings = Settings()
settings.ensure_dirs()
