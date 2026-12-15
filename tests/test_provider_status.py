import json
import unittest
from dataclasses import replace
from io import BytesIO
from urllib.error import HTTPError
from unittest.mock import patch

from rag_system.config import settings
from rag_system.llm import LLMError, OpenAICompatibleProvider
from rag_system.service import KnowledgeBaseService


class ProviderStatusTests(unittest.TestCase):
    def setUp(self):
        self.provider = OpenAICompatibleProvider("synthetic-secret", "https://example.invalid/v1", "test")

    def test_status_distinguishes_authentication_failure_and_recovery(self):
        service = KnowledgeBaseService(replace(settings, llm_api_key=""), self.provider)
        self.assertEqual(service.model_status()["state"], "unverified")
        question = "年假需要提前多久申请？"
        with patch("rag_system.llm.urllib.request.urlopen",
                   side_effect=HTTPError("https://example.invalid", 401, "", {}, None)) as call:
            result = service.ask(question, request_id="auth")
        call.assert_called_once()
        self.assertEqual(result["model_error"], "authentication")
        self.assertEqual(result["generation_mode"], "fallback")
        self.assertIn("3 个工作日", result["citations"][0]["excerpt"])
        self.assertEqual(service.model_status()["state"], "degraded")
        content = {"answer": "提前 3 个工作日", "claims": [
            {"text": "提前 3 个工作日", "citation_ids": [result["citations"][0]["citation_id"]]},
        ]}
        envelope = {"choices": [{"message": {"content": json.dumps(content)}}],
                    "usage": {"total_tokens": 42}}
        with patch("rag_system.llm.urllib.request.urlopen", return_value=BytesIO(json.dumps(envelope).encode())) as call:
            answer = service.ask(question, history=[{"role": "user", "content": "x" * 1200}] * 10)
        request = call.call_args.args[0]
        conversation = json.loads(json.loads(request.data)["messages"][1]["content"])["conversation"]
        self.assertEqual(len(conversation), 4)
        self.assertEqual(sum(len(item["content"]) for item in conversation), 4000)
        self.assertEqual(answer["generation_mode"], "llm")
        status = service.model_status()
        self.assertEqual(status["last_call"]["usage"]["total_tokens"], 42)
        self.assertEqual(status["last_error"]["request_id"], "auth")
        self.assertEqual(status["state"], "available")
        self.assertNotIn("synthetic-secret", repr(status) + repr(self.provider))

    def test_long_retry_after_stops_with_rate_limit(self):
        with patch("rag_system.llm.urllib.request.urlopen", side_effect=HTTPError(
                "https://example.invalid", 429, "", {"Retry-After": "20"}, None)) as call:
            with self.assertRaises(LLMError) as error:
                self.provider.answer("question", [], "test")
        call.assert_called_once()
        self.assertEqual(error.exception.code, "rate_limit")

    def test_missing_key_and_no_evidence_are_distinct(self):
        service = KnowledgeBaseService(replace(settings, llm_enabled=True, llm_api_key=""))
        self.assertEqual(service.model_status()["state"], "not_configured")
        self.assertEqual(service.ask("年假需要提前多久申请？")["answer_status"], "model_not_configured")
        self.assertEqual(service.ask("公司班车每天几点发车？")["answer_status"], "no_evidence")
