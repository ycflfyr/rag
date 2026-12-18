"""Run an isolated browser-test API with a cancellable, slow SSE model upstream."""
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import shutil
import sys
import threading
import time
from tempfile import TemporaryDirectory

import uvicorn


class MockModel(BaseHTTPRequestHandler):
    cancelled = 0
    lock = threading.Lock()

    def do_GET(self):
        if self.path != "/__test/status":
            self.send_error(404)
            return
        with self.__class__.lock:
            count = self.__class__.cancelled
        body = json.dumps({"cancelled": count}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        request = json.loads(self.rfile.read(length))
        prompt = json.loads(request["messages"][1]["content"])
        evidence = prompt["evidence"][0]
        claim = evidence["text"].strip()[:400]
        payload = json.dumps({
            "answer": claim,
            "claims": [{"text": claim, "citation_ids": [evidence["evidence_id"]]}],
        }, ensure_ascii=False)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        try:
            for char in payload:
                packet = json.dumps({"choices": [{"delta": {"content": char}, "finish_reason": None}]}, ensure_ascii=False)
                self.wfile.write(("data: " + packet + "\n\n").encode())
                self.wfile.flush()
                time.sleep(0.035)
            self.wfile.write(b"data: [DONE]\n\n")
            self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            with self.__class__.lock:
                self.__class__.cancelled += 1

    def log_message(self, *_args):
        return


def main():
    root = Path(__file__).resolve().parents[1]
    if not (root / "frontend/dist/index.html").is_file():
        raise SystemExit("Build the Vue frontend before running Playwright.")
    sys.path.insert(0, str(root))
    upstream = ThreadingHTTPServer(("127.0.0.1", 0), MockModel)
    threading.Thread(target=upstream.serve_forever, daemon=True).start()
    try:
        with TemporaryDirectory(prefix="rag-stream-e2e-") as directory:
            workspace = Path(directory)
            documents = workspace / "documents"
            documents.mkdir()
            for name in ("employee_handbook.md", "it_support.md", "product_manual.md"):
                shutil.copyfile(root / "data/documents" / name, documents / name)
            os.environ.update(
                DOCS_DIR=str(documents), INDEX_PATH=str(workspace / "index.pkl"),
                LLM_ENABLED="true", LLM_API_KEY="test-only-key",
                LLM_BASE_URL=f"http://127.0.0.1:{upstream.server_port}/v1",
                LLM_MODEL="stream-cancellation-test", LLM_MAX_RETRIES="0",
                LLM_TIMEOUT_SECONDS="20", RETRIEVAL_STRATEGY="tfidf", MIN_SCORE="0.09",
                CHUNK_SIZE="800", CHUNK_OVERLAP="120", TOP_K="4",
            )
            import app as application

            @application.app.get("/__test/status")
            def mock_status():
                with MockModel.lock:
                    return {"cancelled": MockModel.cancelled}

            uvicorn.run(application.app, host="127.0.0.1", port=8767)
    finally:
        upstream.shutdown()
        upstream.server_close()


if __name__ == "__main__":
    main()
