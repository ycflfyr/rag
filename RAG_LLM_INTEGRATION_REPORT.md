# RAG V2 LLM Integration Report

Test date: 2026-12-15  
Baseline preserved: `2c21ffc` (remote baseline stated for this task); local working history currently uses SHA-1 objects.  
Test mode: local mock provider and no-key extractive fallback. No online LLM request was made.

## Implementation

- Added `LLMProvider` protocol and an OpenAI-compatible Chat Completions adapter.
- API URL, model, key, timeout, and retry count are environment configured. No key is committed.
- Prompt limits generation to retrieved evidence and requests JSON `answer` plus `claims[{text,citation_ids}]`.
- Citation IDs are checked against the retrieved chunks; claims require numeric consistency and a minimum Chinese-character overlap heuristic. The displayed answer is assembled from validated claims.
- Transient HTTP 408/429/5xx and transport failures receive bounded exponential retries. HTTP 400 and invalid response schema are not retried.
- Provider errors fall back to an extractive claim with a real chunk citation. Request IDs are propagated in logs and response data.

## Verification

`python -m unittest discover -s tests -v`: 8 tests passed, covering mock provider success, citation validation/rejection, deterministic chunk metadata, retry on HTTP 503, no retry on HTTP 400, and fallback/request ID behavior. API smoke test returned HTTP 200 and matching `X-Request-ID`; invalid `top_k=99` returned 422.

## Online status

**Blocked:** no `LLM_API_KEY` or `OPENAI_API_KEY` is configured. Real provider authentication, selected model compatibility, real timeout/retry behavior, online quality, and online latency are not claimed as verified. The V2 provider integration and test seam exist, but online LLM acceptance is incomplete until a key is configured in the local environment and the integration/benchmark commands are rerun.
