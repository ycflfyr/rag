# RAG V2 Acceptance Report

Test date: 2026-12-15  
Code base: local working tree derived from the requested `2c21ffc` acceptance baseline.  
LLM mode: mock verification plus no-key extractive HTTP run. No production deployment or real model call was performed.

## Acceptance summary

| Area | Result | Evidence / limitation |
|---|---|---|
| Provider abstraction and env configuration | Implemented | `rag_system/llm.py`, `rag_system/config.py`, `.env.example` |
| Structured response and citation ID validation | Mock passed | Unknown IDs and unsupported numeric claims rejected |
| Citation accuracy | 1.00 among returned answers | 34/34 supported; coverage is only 0.85 due to six threshold refusals |
| Answer correctness | 0.85 | 34/40 answerable cases contain expected keyword and supported citation |
| Recall@5 / MRR@5 | 0.85 / 0.85 | 50-case actual run; Recall meets threshold exactly |
| No-answer refusal | 1.00 | 10/10 no-answer cases refused |
| Retry and invalid request handling | Mock passed | HTTP 503 retried; HTTP 400 called once; schema/citation failures rejected |
| Timeout and fallback | Fallback path mock passed | Injected retryable provider error returns grounded extractive answer; real provider timeout untested |
| API request trace and parameter validation | Passed | Request ID round-trips; invalid `top_k` returns 422 |
| HTTP load | Passed for local no-key mode | 100 requests / 10 workers, zero errors; not real LLM performance |
| Real online LLM | Blocked | No API key is configured |

## Local HTTP performance

Measured against a running local Uvicorn API in extractive/no-key mode: 100 completed requests at concurrency 10, 0 errors (0%); P50 68.53 ms, P95 208.23 ms, P99 213.77 ms, mean 78.30 ms. These values do not represent external model latency.

## Decision

The project is suitable for a **mock-backed V2 architecture demo** and for demonstrating the local retrieval/fallback path. It is **not accepted as a real-LLM V2 demo** until a key is configured and online model, timeout/retry, answer quality, and latency are measured. Citation precision among answered cases meets the numeric goal; answer coverage and correctness remain 0.85 because six valid questions are refused at the current score threshold. No threshold was changed to manufacture a pass.

## Next work

1. Tune retrieval/answerability using a held-out set while keeping the no-answer refusal requirement, then rerun all 50 cases.
2. Configure a provider key locally and run real endpoint compatibility, quality, timeout, retry, and 10-concurrency latency tests.
3. Replace lexical claim-support heuristic with independently labeled semantic support evaluation and human-reviewed citation cases.
