# RAG V2 Citation Quality Report

Test date: 2026-12-15  
Dataset: 50 cases (`tests/data/rag_baseline.json`; 40 answerable, 10 no-answer)  
Mode: no-key extractive fallback; no online model involved.

## Measurement

- Retrieval hit requires an expected source among top five.
- MRR@5 uses the first expected source rank.
- Citation accuracy is the share of answerable cases that returned citations and whose cited excerpt contains the expected evidence keyword with IDs present in the retrieved set.
- Citation coverage is supported citation cases divided by all answerable cases. It exposes cases where the service refuses and therefore returns no citation.
- Answer correctness requires the expected keyword in the answer and in a valid cited excerpt.

## Results

| Metric | Result | Target | Status |
|---|---:|---:|---|
| Recall@5 | 0.85 (34/40) | >= 0.85 | Pass |
| MRR@5 | 0.85 | >= 0.70 | Pass |
| Citation accuracy among answered cases | 1.00 (34/34) | >= 0.95 | Pass |
| Citation coverage over answerable cases | 0.85 (34/40) | report | Limited |
| Answer correctness | 0.85 (34/40) | no numeric target supplied | 0.85 observed |
| No-answer refusal rate | 1.00 (10/10) | >= 0.95 | Pass |

The six failed answerable cases are `q006`, `q013`, `q027`, `q030`, `q034`, and `q036`. They are rejected by the current `MIN_SCORE=0.09`, so no answer or citation is returned. This is a retrieval/answerability coverage issue, not an incorrect citation among returned answers. The threshold was not lowered.

## Limits

Expected-keyword matching is a dataset-level proxy for support, while runtime support validation uses a numeric check and character-overlap heuristic. This does not establish semantic entailment. Human review or an independent entailment evaluation remains necessary for strong citation quality claims.
