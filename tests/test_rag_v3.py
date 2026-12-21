import json
import unittest
from io import BytesIO
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from rag_system.llm import LLMError, OpenAICompatibleProvider, validate_llm_answer
from rag_system.qa import REFUSAL


class ProviderMetricsTests(unittest.TestCase):
    evidence = [{"chunk_uid": "chunk", "source": "policy.md", "text": "年假需要提前 3 个工作日申请。"}]

    def setUp(self):
        self.provider = OpenAICompatibleProvider("test-key", "https://example.invalid/v1", "test", 0.1, 2)

    def test_timeout_and_503_retry_then_record_provider_usage(self):
        content = {"answer": "提前 3 个工作日", "claims": [
            {"text": "年假需要提前 3 个工作日申请。", "citation_ids": ["chunk"]},
        ]}
        response = BytesIO(json.dumps({
            "choices": [{"message": {"content": json.dumps(content)}}],
            "usage": {"prompt_tokens": 30, "completion_tokens": 10, "total_tokens": 40},
        }).encode())
        failures = [URLError(TimeoutError()), HTTPError("https://example.invalid", 503, "", {}, None)]
        with patch("rag_system.llm.urllib.request.urlopen", side_effect=[*failures, response]) as calls, \
                patch("rag_system.llm.time.sleep") as sleep:
            result = self.provider.answer("年假怎么申请？", self.evidence, "v3-test")
        self.assertEqual(calls.call_count, 3)
        self.assertTrue(all(call.kwargs["timeout"] == 0.1 for call in calls.call_args_list))
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [0.5, 1.0])
        metrics = result["_provider_metrics"]
        self.assertEqual((metrics["retries"], metrics["timeouts"]), (2, 1))
        self.assertEqual(metrics["usage"]["total_tokens"], 40)
        self.assertEqual(validate_llm_answer(result, self.evidence)[1][0]["citation_ids"], ["chunk"])

    def test_exhausted_timeout_preserves_counts(self):
        with patch("rag_system.llm.urllib.request.urlopen", side_effect=TimeoutError()), \
                patch("rag_system.llm.time.sleep"):
            with self.assertRaises(LLMError) as error:
                self.provider.answer("question", self.evidence, "v3-timeout")
        self.assertEqual(error.exception.metrics["timeouts"], 3)
        self.assertEqual(error.exception.metrics["retries"], 2)
        self.assertIsNone(error.exception.metrics["usage"])

    def test_400_is_not_retried(self):
        with patch("rag_system.llm.urllib.request.urlopen",
                   side_effect=HTTPError("https://example.invalid", 400, "", {}, None)) as calls:
            with self.assertRaises(LLMError) as error:
                self.provider.answer("question", self.evidence, "v3-400")
        calls.assert_called_once()
        self.assertEqual(error.exception.metrics["retries"], 0)

    def test_model_prose_without_citations_becomes_refusal(self):
        self.assertEqual(validate_llm_answer({"answer": "unverified fact", "claims": []}, self.evidence),
                         (REFUSAL, []))


class ReciprocalRankFusionTests(unittest.TestCase):
    def test_rrf_returns_stable_scores_and_keeps_lexical_only_hits(self):
        from dataclasses import replace
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from rag_system.config import settings
        from rag_system.service import KnowledgeBaseService

        with TemporaryDirectory() as directory:
            config = replace(settings, docs_dir=Path(directory) / "docs", index_path=Path(directory) / "index",
                             llm_enabled=False, retrieval_strategy="rrf", min_score=0)
            config.ensure_dirs()
            service = KnowledgeBaseService(config)
            service.add_uploaded_file("policy.txt", "异地差旅出发前需要提交审批，流程编号 TR-882。".encode())
            service.rebuild()
            first = service.candidates("差旅 TR-882", 5)
            second = service.candidates("差旅 TR-882", 5)
            self.assertTrue(first)
            self.assertEqual([item["chunk_uid"] for item in first], [item["chunk_uid"] for item in second])
            self.assertTrue(all(item["score"] > 0 for item in first))
