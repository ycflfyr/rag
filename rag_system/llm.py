from __future__ import annotations

import json
import logging
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Protocol

from .qa import REFUSAL

logger = logging.getLogger(__name__)


class LLMError(RuntimeError):
    def __init__(self, message: str, *, retryable: bool = False):
        super().__init__(message)
        self.retryable = retryable
        self.metrics: dict[str, Any] = {}


class LLMProvider(Protocol):
    def answer(self, question: str, evidence: list[dict[str, Any]], request_id: str) -> dict[str, Any]: ...


@dataclass(frozen=True)
class OpenAICompatibleProvider:
    api_key: str
    base_url: str
    model: str
    timeout_seconds: float = 20
    max_retries: int = 2

    def answer(self, question: str, evidence: list[dict[str, Any]], request_id: str) -> dict[str, Any]:
        if not self.api_key:
            raise LLMError("LLM API key is not configured")
        evidence_text = "\n\n".join(
            f"[evidence_id={item['chunk_uid']}] source={item['source']} metadata={json.dumps(item.get('metadata', {}), ensure_ascii=False)}\n{item['text']}"
            for item in evidence
        )
        system = (
            "Answer only from the supplied evidence. If the evidence is insufficient, return an empty claims array and an explicit refusal answer. "
            "Return one JSON object with keys answer (string) and claims (array of objects with text (string) and citation_ids (array of evidence_id strings)). "
            "Every factual claim must cite one or more supplied evidence_id values. Never invent citation IDs."
        )
        user = f"Question:\n{question}\n\nEvidence:\n{evidence_text}"
        body = json.dumps({
            "model": self.model,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }).encode("utf-8")
        endpoint = self.base_url.rstrip("/") + "/chat/completions"
        request = urllib.request.Request(endpoint, data=body, headers={
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "X-Request-ID": request_id,
        }, method="POST")

        started = time.perf_counter()
        timeouts = 0
        usage = None
        for attempt in range(self.max_retries + 1):
            error = None
            try:
                with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
                    payload = json.loads(response.read().decode("utf-8"))
                raw_usage = payload.get("usage") if isinstance(payload, dict) else None
                if isinstance(raw_usage, dict):
                    usage = {
                        key: raw_usage[key]
                        for key in ("prompt_tokens", "completion_tokens", "total_tokens")
                        if type(raw_usage.get(key)) is int and raw_usage[key] >= 0
                    } or None
                content = payload["choices"][0]["message"]["content"]
                if not isinstance(content, str):
                    raise LLMError("LLM returned non-text content")
                parsed = json.loads(content)
                if not isinstance(parsed, dict) or not isinstance(parsed.get("answer"), str) or not isinstance(parsed.get("claims"), list):
                    raise LLMError("LLM response does not match the required answer schema")
            except urllib.error.HTTPError as exc:
                retryable = exc.code in {408, 429, 500, 502, 503, 504}
                timeouts += exc.code == 408
                logger.warning("llm_http_error request_id=%s status=%s attempt=%s", request_id, exc.code, attempt + 1)
                exc.close()
                error = LLMError(f"LLM HTTP error {exc.code}", retryable=retryable)
            except OSError as exc:
                timed_out = isinstance(exc, TimeoutError) or isinstance(getattr(exc, "reason", None), TimeoutError)
                timeouts += timed_out
                logger.warning("llm_transport_error request_id=%s attempt=%s type=%s", request_id, attempt + 1, type(exc).__name__)
                error = LLMError("LLM request timed out" if timed_out else "LLM transport failed", retryable=True)
            except (ValueError, KeyError, IndexError, TypeError):
                error = LLMError("LLM returned invalid structured JSON")
            except LLMError as exc:
                error = exc
            metrics = {
                "attempts": attempt + 1, "retries": attempt, "timeouts": timeouts,
                "elapsed_ms": round((time.perf_counter() - started) * 1000, 3),
                "usage": usage,
            }
            if error is None:
                return {**parsed, "_provider_metrics": metrics}
            if not error.retryable or attempt >= self.max_retries:
                error.metrics = metrics
                raise error
            time.sleep(min(0.5 * (2 ** attempt), 2.0))
        raise LLMError("LLM request failed")


def citation_claim_supported(claim: str, evidence: str) -> bool:
    claim_numbers = set(re.findall(r"\d+(?:\.\d+)?", claim))
    evidence_numbers = set(re.findall(r"\d+(?:\.\d+)?", evidence))
    if not claim_numbers.issubset(evidence_numbers):
        return False
    claim_chars = {char for char in claim if "\u4e00" <= char <= "\u9fff"}
    if not claim_chars:
        return True
    evidence_chars = {char for char in evidence if "\u4e00" <= char <= "\u9fff"}
    return len(claim_chars & evidence_chars) / len(claim_chars) >= 0.35


def validate_llm_answer(payload: dict[str, Any], evidence: list[dict[str, Any]]) -> tuple[str, list[dict[str, Any]]]:
    evidence_by_id = {item["chunk_uid"]: item for item in evidence}
    claims: list[dict[str, Any]] = []
    for item in payload.get("claims", []):
        if not isinstance(item, dict) or not isinstance(item.get("text"), str):
            raise LLMError("LLM claim has invalid shape")
        text = item["text"].strip()
        citation_ids = item.get("citation_ids")
        if not text or not isinstance(citation_ids, list) or not citation_ids:
            raise LLMError("Every answer claim must cite evidence")
        if any(not isinstance(cid, str) or cid not in evidence_by_id for cid in citation_ids):
            raise LLMError("LLM cited an evidence ID that was not retrieved")
        cited_text = "\n".join(evidence_by_id[cid]["text"] for cid in citation_ids)
        if not citation_claim_supported(text, cited_text):
            raise LLMError("LLM claim is not sufficiently supported by its cited evidence")
        claims.append({"text": text, "citation_ids": list(dict.fromkeys(citation_ids))})

    answer = payload.get("answer", "").strip()
    if claims and answer:
        # Build the user-visible answer only from individually validated claims.
        return "\n".join(claim["text"] for claim in claims), claims
    if not claims and answer:
        return REFUSAL, []
    raise LLMError("LLM response contains no answer")
