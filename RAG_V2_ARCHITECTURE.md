# RAG V2 Architecture

## Scope

V2 keeps the existing ingestion and TF-IDF retrieval design and adds a provider boundary for evidence-grounded generation. Agent orchestration, RBAC, persistent chat sessions, and production deployment are out of scope.

## Request flow

1. FastAPI validates `question` and `top_k`, creates or accepts `X-Request-ID`, and logs request status and duration.
2. `KnowledgeBaseService` searches the indexed chunks and applies `MIN_SCORE`. Empty results produce an explicit refusal without calling an LLM.
3. Retrieved chunks carry stable `chunk_uid` values plus source path, file type, page range, character offsets, and document identity.
4. The `LLMProvider` protocol accepts a question, retrieved evidence, and request ID. `OpenAICompatibleProvider` sends only these evidence chunks to a Chat Completions compatible endpoint and requests JSON claims.
5. The validator rejects malformed claims, citation IDs absent from this request's retrieval, unsupported numeric claims, and low lexical support. User-visible answer text is assembled from validated claims, so unvalidated prose in the model's `answer` field is not shown.
6. Provider/validation failures return an extractive answer tied to the top retrieved chunk. No-retrieval cases remain refusals.

## Configuration

`LLM_ENABLED`, `LLM_API_KEY` (or `OPENAI_API_KEY`), `LLM_BASE_URL`, `LLM_MODEL`, `LLM_TIMEOUT_SECONDS`, and `LLM_MAX_RETRIES` are read from environment variables. Secrets are not stored in source. Empty API key means no provider is constructed and the service runs extractive mode.

Retries are limited to HTTP 408, 429, 5xx transient statuses and URL/timeout transport failures. Invalid request statuses and malformed JSON/schema responses are not retried. Backoff is exponential with a 2 second cap. A provider error is logged with request ID and results in extractive fallback.

## Observability and limitations

HTTP logs are JSON records with request ID, route, status, and duration. Provider errors include request ID, attempt, and status/type without logging prompts, evidence, or credentials. Current lexical claim support is a conservative heuristic, not a semantic entailment model; validated IDs prove provenance but do not by themselves prove full semantic entailment. Use human-reviewed labels or a dedicated entailment evaluator before treating the metric as production assurance.

The OpenAI-compatible adapter has been exercised only with a local mock transport because no API key is configured. Endpoint/model compatibility and real-provider latency remain unverified.
