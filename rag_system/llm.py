from __future__ import annotations

import json
import logging
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Protocol

logger = logging.getLogger(__name__)


class LLMError(RuntimeError):
    def __init__(self, message: str, *, retryable: bool = False):
        super().__init__(message)
        self.retryable = retryable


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

        for attempt in range(self.max_retries + 1):
            try:
                with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
                    payload = json.loads(response.read().decode("utf-8"))
                content = payload["choices"][0]["message"]["content"]
                if not isinstance(content, str):
                    raise LLMError("LLM returned non-text content")
                parsed = json.loads(content)
                if not isinstance(parsed.get("answer"), str) or not isinstance(parsed.get("claims"), list):
                    raise LLMError("LLM response does not match the required answer schema")
                return parsed
            except urllib.error.HTTPError as exc:
                retryable = exc.code in {408, 429, 500, 502, 503, 504}
                logger.warning("llm_http_error request_id=%s status=%s attempt=%s", request_id, exc.code, attempt + 1)
                if not retryable or attempt >= self.max_retries:
                    raise LLMError(f"LLM HTTP error {exc.code}", retryable=retryable) from exc
            except (TimeoutError, urllib.error.URLError) as exc:
                logger.warning("llm_transport_error request_id=%s attempt=%s type=%s", request_id, attempt + 1, type(exc).__name__)
                if attempt >= self.max_retries:
                    raise LLMError("LLM request timed out or transport failed", retryable=True) from exc
            except (json.JSONDecodeError, KeyError, IndexError, TypeError) as exc:
                raise LLMError("LLM returned invalid structured JSON") from exc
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
        return answer, []
    raise LLMError("LLM response contains no answer")
