from __future__ import annotations

import json
import unittest
from dataclasses import asdict
from unittest.mock import patch

from rag_system.config import settings
from rag_system.ingestion import load_directory
from rag_system.llm import LLMError, OpenAICompatibleProvider, validate_llm_answer
from rag_system.service import KnowledgeBaseService


class RagV2Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.chunks = load_directory(settings.docs_dir, settings.chunk_size, settings.chunk_overlap)
        cls.evidence = [asdict(cls.chunks[0])]

    def test_chunk_ids_are_stable_and_metadata_is_preserved(self) -> None:
        again = load_directory(settings.docs_dir, settings.chunk_size, settings.chunk_overlap)
        self.assertEqual([chunk.chunk_uid for chunk in self.chunks], [chunk.chunk_uid for chunk in again])
        self.assertTrue(all(chunk.metadata["document_uid"] and "char_start" in chunk.metadata for chunk in again))

    def test_answer_uses_validated_claims_and_retrieved_citations(self) -> None:
        evidence = self.evidence
        claim_text = evidence[0]["text"][:30]
        answer, claims = validate_llm_answer({
            "answer": "unverified extra content",
            "claims": [{"text": claim_text, "citation_ids": [evidence[0]["chunk_uid"]]}],
        }, evidence)
        self.assertEqual(answer, claim_text)
        self.assertEqual(claims[0]["citation_ids"], [evidence[0]["chunk_uid"]])

    def test_unknown_citation_id_is_rejected(self) -> None:
        with self.assertRaises(LLMError):
            validate_llm_answer({"answer": "事实", "claims": [{"text": "事实", "citation_ids": ["unknown"]}]}, self.evidence)

    def test_unsupported_numeric_claim_is_rejected(self) -> None:
        with self.assertRaises(LLMError):
            validate_llm_answer({"answer": "金额 999", "claims": [{"text": "金额 999", "citation_ids": [self.evidence[0]["chunk_uid"]]}]}, self.evidence)

    def test_provider_retries_temporary_http_error_then_succeeds(self) -> None:
        payload = {"choices": [{"message": {"content": json.dumps({"answer": "ok", "claims": []})}}]}

        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def read(self):
                return json.dumps(payload).encode()

        calls = []

        def fake_urlopen(*_args, **_kwargs):
            calls.append(1)
            if len(calls) == 1:
                import urllib.error
                raise urllib.error.HTTPError("https://example.invalid", 503, "retry", {}, None)
            return Response()

        provider = OpenAICompatibleProvider("test-key", "https://example.invalid/v1", "test", max_retries=1)
        with patch("rag_system.llm.urllib.request.urlopen", side_effect=fake_urlopen), patch("rag_system.llm.time.sleep") as sleep:
            provider.answer("q", self.evidence, "request-test")
        self.assertEqual(len(calls), 2)
        sleep.assert_called_once()

    def test_provider_does_not_retry_invalid_request_status(self) -> None:
        import urllib.error

        provider = OpenAICompatibleProvider("test-key", "https://example.invalid/v1", "test", max_retries=3)
        with patch("rag_system.llm.urllib.request.urlopen", side_effect=urllib.error.HTTPError("https://example.invalid", 400, "bad request", {}, None)) as call:
            with self.assertRaises(LLMError):
                provider.answer("q", self.evidence, "request-test")
        call.assert_called_once()

    def test_llm_failure_returns_grounded_fallback_and_request_id(self) -> None:
        class FailingProvider:
            def answer(self, *_args):
                raise LLMError("simulated timeout", retryable=True)

        service = KnowledgeBaseService(llm_provider=FailingProvider())
        result = service.ask("年假需要提前多久申请？", top_k=5, request_id="req-test")
        self.assertEqual(result["generation_mode"], "fallback")
        self.assertEqual(result["request_id"], "req-test")
        self.assertTrue(result["citations"])
        self.assertTrue({citation["citation_id"] for citation in result["citations"]}.issubset({source["chunk_uid"] for source in result["sources"]}))

    def test_mock_provider_success_returns_only_validated_claims(self) -> None:
        class MockProvider:
            def answer(self, _question, evidence, _request_id):
                text = evidence[0]["text"]
                return {"answer": "unverified prose", "claims": [{"text": text, "citation_ids": [evidence[0]["chunk_uid"]]}]}

        result = KnowledgeBaseService(llm_provider=MockProvider()).ask("年假需要提前多久申请？", top_k=5, request_id="mock-success")
        self.assertEqual(result["generation_mode"], "llm")
        self.assertEqual(result["answer"], result["claims"][0]["text"])
        self.assertEqual(result["request_id"], "mock-success")


if __name__ == "__main__":
    unittest.main()
