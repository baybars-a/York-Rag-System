# Failure-Mode Analysis

Hand-written eval set: **36 in-scope** + **40 out-of-scope** questions, evaluated at **k = 5** with refusal threshold **0.3**. Questions are paraphrased so they do not share vocabulary with their source policy; ground truth is document-level.

## In-scope outcomes

| Outcome | Count | % of in-scope | 95% CI |
|---------|------:|--------------:|:------:|
| Correct — relevant chunk in top-k and gate open | 16 | 44% | [30%, 60%] |
| False refusal — retrieved, but gate wrongly closed | 13 | 36% | [22%, 52%] |
| Reranker demotion — in candidate pool, ranked out of top-k | 6 | 17% | [8%, 32%] |
| Retrieval miss — neither BM25 nor vector surfaced it | 1 | 3% | [0%, 14%] |

**Overall success rate: 44%** (16/36, 95% CI [30%, 60%]).

## Failure breakdown (share of the errors)

| Failure mode | Count | % of failures |
|--------------|------:|--------------:|
| Retrieval miss | 1 | 5% |
| Reranker demotion | 6 | 30% |
| False refusal | 13 | 65% |

## Where the answer was, when we got it wrong

For every non-success in-scope question, which retriever's candidate list actually contained a relevant chunk. This quantifies how often hybrid retrieval matters.

| Situation | Count |
|-----------|------:|
| both retrievers had it | 12 |
| bm25 only had it | 0 |
| vector only had it | 7 |
| neither retriever had it | 1 |

## Refusal gate (out-of-scope)

n = 40. At this sample size the intervals below span most of the range — read them as "we do not yet know", not as a measured rate.

| Outcome | Count | % of out-of-scope | 95% CI |
|---------|------:|------------------:|:------:|
| Correct refusal | 28 | 70% | [55%, 82%] |
| False answer (would hallucinate) | 12 | 30% | [18%, 45%] |

## Per-question detail

| id | scope | outcome | top relevance | in bm25 | in vector |
|----|-------|---------|--------------:|:-------:|:---------:|
| hw01 | in | false_refusal | 0.0 | yes | yes |
| hw02 | in | false_refusal | 0.014 | yes | yes |
| hw03 | in | false_refusal | 0.0 |  | yes |
| hw04 | in | false_refusal | 0.017 | yes | yes |
| hw05 | in | retrieval_miss | 0.004 |  |  |
| hw06 | in | success | 0.987 | yes | yes |
| hw07 | in | false_refusal | 0.189 |  | yes |
| hw08 | in | success | 0.966 | yes | yes |
| hw09 | in | rerank_demotion | 0.005 |  | yes |
| hw10 | in | false_refusal | 0.002 | yes | yes |
| hw11 | in | success | 0.847 |  | yes |
| hw12 | in | success | 0.949 |  | yes |
| hw13 | in | false_refusal | 0.137 | yes | yes |
| hw14 | in | false_refusal | 0.016 |  | yes |
| hw15 | in | rerank_demotion | 0.942 |  | yes |
| hw16 | in | false_refusal | 0.004 | yes | yes |
| hw17 | in | rerank_demotion | 0.089 | yes | yes |
| hw18 | in | success | 0.649 | yes | yes |
| hw19 | in | success | 0.999 | yes | yes |
| hw20 | in | success | 0.955 | yes | yes |
| hw21 | in | success | 0.397 | yes | yes |
| hw22 | in | success | 0.994 | yes | yes |
| hw23 | in | success | 0.376 | yes | yes |
| hw24 | in | rerank_demotion | 0.003 |  | yes |
| hw25 | in | success | 0.974 | yes | yes |
| hw26 | in | false_refusal | 0.249 | yes | yes |
| hw27 | in | success | 0.965 | yes | yes |
| hw28 | in | rerank_demotion | 0.766 | yes | yes |
| hw29 | in | success | 0.355 | yes | yes |
| hw30 | in | success | 0.413 | yes | yes |
| hw31 | in | false_refusal | 0.092 | yes | yes |
| hw32 | in | rerank_demotion | 0.003 |  | yes |
| hw33 | in | false_refusal | 0.029 | yes | yes |
| hw34 | in | false_refusal | 0.0 | yes | yes |
| hw35 | in | success | 0.904 | yes | yes |
| hw36 | in | success | 0.985 | yes | yes |
| oos01 | oos | correct_refusal |  |  |  |
| oos02 | oos | correct_refusal |  |  |  |
| oos03 | oos | correct_refusal |  |  |  |
| oos04 | oos | correct_refusal |  |  |  |
| oos05 | oos | correct_refusal |  |  |  |
| oos06 | oos | correct_refusal |  |  |  |
| oos07 | oos | false_answer |  |  |  |
| oos08 | oos | false_answer |  |  |  |
| oos09 | oos | correct_refusal |  |  |  |
| oos10 | oos | correct_refusal |  |  |  |
| oos11 | oos | correct_refusal |  |  |  |
| oos12 | oos | correct_refusal |  |  |  |
| oos13 | oos | false_answer |  |  |  |
| oos14 | oos | false_answer |  |  |  |
| oos15 | oos | false_answer |  |  |  |
| oos16 | oos | correct_refusal |  |  |  |
| oos17 | oos | correct_refusal |  |  |  |
| oos18 | oos | correct_refusal |  |  |  |
| oos19 | oos | correct_refusal |  |  |  |
| oos20 | oos | correct_refusal |  |  |  |
| oos21 | oos | correct_refusal |  |  |  |
| oos22 | oos | correct_refusal |  |  |  |
| oos23 | oos | correct_refusal |  |  |  |
| oos24 | oos | correct_refusal |  |  |  |
| oos25 | oos | correct_refusal |  |  |  |
| oos26 | oos | false_answer |  |  |  |
| oos27 | oos | correct_refusal |  |  |  |
| oos28 | oos | correct_refusal |  |  |  |
| oos29 | oos | correct_refusal |  |  |  |
| oos30 | oos | false_answer |  |  |  |
| oos31 | oos | false_answer |  |  |  |
| oos32 | oos | false_answer |  |  |  |
| oos33 | oos | correct_refusal |  |  |  |
| oos34 | oos | correct_refusal |  |  |  |
| oos35 | oos | correct_refusal |  |  |  |
| oos36 | oos | false_answer |  |  |  |
| oos37 | oos | correct_refusal |  |  |  |
| oos38 | oos | false_answer |  |  |  |
| oos39 | oos | false_answer |  |  |  |
| oos40 | oos | correct_refusal |  |  |  |

---
_Buckets are mechanically defined (see `scripts/error_analysis.py` docstring); no human judgement enters the classification. Generation-level failures (hallucination despite correct retrieval, citation accuracy) are a separate layer and are not measured here._