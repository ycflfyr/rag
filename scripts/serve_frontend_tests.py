"""Serve the built frontend with an isolated copy of the sample knowledge base."""
import os
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

import uvicorn


def main():
    root = Path(__file__).resolve().parents[1]
    if not (root / "frontend/dist/index.html").is_file():
        raise SystemExit("Build the Vue frontend before running Playwright.")
    sys.path.insert(0, str(root))
    with TemporaryDirectory(prefix="rag-vue-test-") as directory:
        workspace = Path(directory)
        documents = workspace / "documents"
        documents.mkdir()
        for name in ("employee_handbook.md", "it_support.md", "product_manual.md"):
            shutil.copyfile(root / "data/documents" / name, documents / name)
        # Isolate sample data and use the original retrieval controls.
        os.environ.update(
            DOCS_DIR=str(documents), INDEX_PATH=str(workspace / "index.pkl"),
            LLM_ENABLED="false", RETRIEVAL_STRATEGY="tfidf", MIN_SCORE="0.09",
            CHUNK_SIZE="800", CHUNK_OVERLAP="120", TOP_K="4",
        )
        uvicorn.run("app:app", host="127.0.0.1", port=8766)


if __name__ == "__main__":
    main()
