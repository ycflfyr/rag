import asyncio
import json
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from rag_system.llm import OpenAICompatibleProvider
from rag_system.sessions import Sessions
from rag_system.streaming import stream_answer


EVIDENCE = [{"chunk_uid": "chunk-1", "source": "policy.md", "text": "年假需要提前 3 个工作日申请。"}]


class _Upstream(BaseHTTPRequestHandler):
    received = []
    release = threading.Event()

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length))
        self.__class__.received.append(body)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Connection", "close")
        self.end_headers()
        payload = json.dumps({"answer": "年假需提前 3 个工作日申请。", "claims": [
            {"text": "年假需提前 3 个工作日申请。", "citation_ids": ["chunk-1"]}
        ]}, ensure_ascii=False)
        for part in (payload[:18], payload[18:]):
            packet = json.dumps({"choices": [{"delta": {"content": part}, "finish_reason": None}]}, ensure_ascii=False)
            self.wfile.write(("data: " + packet + "\n\n").encode())
            self.wfile.flush()
            time.sleep(0.03)
        self.wfile.write(b"data: [DONE]\n\n")
        self.wfile.flush()

    def log_message(self, *_args):
        return


class _Store:
    def __init__(self, running=True):
        self.state = running
        self.finished = []

    def running(self, _session, _turn):
        return self.state

    def finish(self, _session, _turn, state, result=None):
        if self.finished and self.finished[-1][0] != "running":
            return False
        self.finished.append((state, result))
        self.state = False
        return True


class StreamingAcceptanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _Upstream.received = []
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), _Upstream)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def test_provider_reads_upstream_sse_incrementally_and_validates_citations(self):
        provider = OpenAICompatibleProvider("test-key", f"http://127.0.0.1:{self.server.server_port}/v1", "test", 2, 0)
        events = list(provider.stream_answer("年假怎么申请？", EVIDENCE, "stream-test"))
        deltas = [item["text"] for item in events if item["type"] == "delta"]
        final = [item["payload"] for item in events if item["type"] == "final"][0]
        self.assertGreaterEqual(len(deltas), 1)
        self.assertIn("stream", self.__class__._last_request())
        self.assertTrue(self.__class__._last_request()["stream"])
        self.assertEqual(final["claims"][0]["citation_ids"], ["chunk-1"])

    @classmethod
    def _last_request(cls):
        return cls.server and _Upstream.received[-1]

    def test_stream_bridge_persists_only_completed_result(self):
        store = _Store()

        def generate(_cancel):
            yield {"type": "delta", "text": "片段一"}
            yield {"type": "delta", "text": "片段二"}
            yield {"type": "final", "result": {"answer": "片段一片段二"}}

        async def collect():
            return [frame async for frame in stream_answer(store, "s", "t", "问题", generate)]

        frames = asyncio.run(collect())
        self.assertIn("event: complete", "".join(frames))
        self.assertEqual(store.finished[0][0], "completed")

    def test_stop_before_final_never_persists_completion(self):
        store = _Store()

        def generate(cancel):
            yield {"type": "delta", "text": "片段"}
            store.state = False
            while not cancel.is_set():
                time.sleep(0.01)
            return

        async def collect():
            return [frame async for frame in stream_answer(store, "s", "t", "问题", generate)]

        frames = asyncio.run(collect())
        self.assertIn("event: interrupted", "".join(frames))
        self.assertNotIn("completed", [state for state, _ in store.finished])


if __name__ == "__main__":
    unittest.main()
