"""Run isolated HTTP-level SSE checks against a local FastAPI process."""
from __future__ import annotations

import http.client
import json
import os
from pathlib import Path
import shutil
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from tempfile import TemporaryDirectory


class Upstream(BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        self.rfile.read(length)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        answer = json.dumps({"answer": "证据不足，无法回答。", "claims": []}, ensure_ascii=False)
        for char in answer:
            try:
                packet = json.dumps({"choices": [{"delta": {"content": char}, "finish_reason": None}]}, ensure_ascii=False)
                self.wfile.write(("data: " + packet + "\n\n").encode())
                self.wfile.flush()
                time.sleep(0.01)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                return
        self.wfile.write(b"data: [DONE]\n\n")
        self.wfile.flush()

    def log_message(self, *_args):
        return


def request(port, method, path, body=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    encoded = json.dumps(body, ensure_ascii=False).encode() if body is not None else None
    conn.request(method, path, encoded, {"Content-Type": "application/json"} if encoded else {})
    response = conn.getresponse()
    payload = response.read()
    return response.status, json.loads(payload) if payload else None


def stream(port, session, stop_after_delta=False):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
    conn.request("POST", f"/api/sessions/{session}/stream", json.dumps({"question": "年假怎么申请？"}).encode(), {"Content-Type": "application/json", "Accept": "text/event-stream"})
    response = conn.getresponse()
    events = []
    turn_id = None
    while True:
        line = response.readline()
        if not line:
            break
        if line.startswith(b"event: "):
            name = line.decode().strip().split(": ", 1)[1]
            data = response.readline().decode().strip()
            payload = json.loads(data.split(": ", 1)[1])
            events.append(name)
            if name == "start":
                turn_id = payload.get("id")
            if stop_after_delta and name == "delta":
                request(port, "POST", f"/api/sessions/{session}/turns/{turn_id}/stop")
            if name in {"complete", "error", "interrupted"}:
                break
    conn.close()
    return response.status, events


def disconnect(port, session):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
    conn.request("POST", f"/api/sessions/{session}/stream", json.dumps({"question": "年假怎么申请？"}).encode(), {"Content-Type": "application/json", "Accept": "text/event-stream"})
    response = conn.getresponse()
    response.readline()
    response.readline()
    conn.close()
    time.sleep(0.3)


def main():
    root = Path(__file__).resolve().parents[1]
    upstream = ThreadingHTTPServer(("127.0.0.1", 0), Upstream)
    threading.Thread(target=upstream.serve_forever, daemon=True).start()
    port = 8799
    with TemporaryDirectory(prefix="rag-v31-http-") as directory:
        workspace = Path(directory)
        docs = workspace / "documents"
        docs.mkdir()
        shutil.copyfile(root / "data/documents/employee_handbook.md", docs / "employee_handbook.md")
        env = os.environ.copy()
        env.update({"DOCS_DIR": str(docs), "INDEX_PATH": str(workspace / "index.pkl"), "LLM_ENABLED": "true",
                    "LLM_API_KEY": "local-test", "LLM_BASE_URL": f"http://127.0.0.1:{upstream.server_port}/v1",
                    "LLM_MODEL": "local-test", "PORT": str(port)})
        process = subprocess.Popen([str(root / ".venv/Scripts/python.exe"), "-m", "uvicorn", "app:app", "--host", "127.0.0.1", "--port", str(port)], cwd=root, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(100):
                try:
                    status, _ = request(port, "GET", "/api/health")
                    if status == 200:
                        break
                except OSError:
                    time.sleep(0.1)
            _, session = request(port, "POST", "/api/sessions")
            normal_status, normal_events = stream(port, session["id"])
            _, stop_session = request(port, "POST", "/api/sessions")
            stop_status, stop_events = stream(port, stop_session["id"], stop_after_delta=True)
            _, stored = request(port, "GET", f"/api/sessions/{stop_session['id']}")
            _, disconnect_session = request(port, "POST", "/api/sessions")
            disconnect(port, disconnect_session["id"])
            _, disconnected = request(port, "GET", f"/api/sessions/{disconnect_session['id']}")
            print(json.dumps({"normal_http_status": normal_status, "normal_events": normal_events,
                              "stop_http_status": stop_status, "stop_events": stop_events,
                              "stopped_turn_states": [turn["state"] for turn in stored["turns"]],
                              "disconnect_turn_states": [turn["state"] for turn in disconnected["turns"]]}, ensure_ascii=False))
        finally:
            process.terminate()
            process.wait(timeout=10)
    upstream.shutdown()
    upstream.server_close()


if __name__ == "__main__":
    main()
