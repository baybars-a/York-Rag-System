# Retrieval Ablation Benchmark

Known-item retrieval over **36 in-scope questions**. Higher is better throughout.

**Hit-rate@k is the headline metric**: did a chunk from the correct source document surface in the top-k? Recall@k is reported alongside it but is *structurally capped* under document-level labels — a document owns many chunks, so recall@5 cannot exceed 5/|relevant| however good the retriever is. Do not compare recall@k across runs with different chunk sizes; compare hit-rate@k.

All rates carry their sample size. With n=36 the intervals are wide — differences smaller than the interval width are not conclusive.

## Cutoff k = 1

| Mode | Hit-rate@k | 95% CI | Recall@k (capped) | MRR@k | nDCG@k |
|------|-----------:|:------:|------------------:|------:|-------:|
| `bm25_only` | 0.167 | [0.056, 0.306] | 0.025 | 0.167 | 0.167 |
| `vector_only` | 0.583 | [0.417, 0.750] | 0.073 | 0.583 | 0.583 |
| `hybrid_rrf` | 0.500 | [0.333, 0.667] | 0.067 | 0.500 | 0.500 |
| `full_rerank` | 0.583 | [0.417, 0.750] | 0.078 | 0.583 | 0.583 |

## Cutoff k = 3

| Mode | Hit-rate@k | 95% CI | Recall@k (capped) | MRR@k | nDCG@k |
|------|-----------:|:------:|------------------:|------:|-------:|
| `bm25_only` | 0.389 | [0.222, 0.556] | 0.055 | 0.255 | 0.180 |
| `vector_only` | 0.722 | [0.556, 0.861] | 0.149 | 0.648 | 0.525 |
| `hybrid_rrf` | 0.750 | [0.611, 0.889] | 0.129 | 0.606 | 0.443 |
| `full_rerank` | 0.778 | [0.639, 0.917] | 0.168 | 0.662 | 0.533 |

## Cutoff k = 5

| Mode | Hit-rate@k | 95% CI | Recall@k (capped) | MRR@k | nDCG@k |
|------|-----------:|:------:|------------------:|------:|-------:|
| `bm25_only` | 0.500 | [0.333, 0.667] | 0.066 | 0.278 | 0.160 |
| `vector_only` | 0.778 | [0.639, 0.917] | 0.222 | 0.661 | 0.509 |
| `hybrid_rrf` | 0.778 | [0.639, 0.889] | 0.173 | 0.613 | 0.418 |
| `full_rerank` | 0.778 | [0.639, 0.917] | 0.215 | 0.662 | 0.485 |

## Cutoff k = 10

| Mode | Hit-rate@k | 95% CI | Recall@k (capped) | MRR@k | nDCG@k |
|------|-----------:|:------:|------------------:|------:|-------:|
| `bm25_only` | 0.556 | [0.389, 0.722] | 0.089 | 0.287 | 0.144 |
| `vector_only` | 0.889 | [0.778, 0.972] | 0.346 | 0.673 | 0.481 |
| `hybrid_rrf` | 0.861 | [0.750, 0.972] | 0.261 | 0.624 | 0.389 |
| `full_rerank` | 0.861 | [0.722, 0.972] | 0.312 | 0.672 | 0.450 |

## Refusal gate

Threshold = cross-encoder relevance ≥ **0.3**.

| Metric | Value | n | 95% CI |
|--------|------:|--:|:------:|
| In-scope answer rate (want high) | 50.0% | 36 | [34%, 66%] |
| Out-of-scope refusal rate (want high) | 70.0% | 40 | [55%, 82%] |

Confusion counts: {'tp': 18, 'fn': 18, 'tn': 28, 'fp': 12}

_Caveat: ground truth is document-level — any chunk of an acceptable source document counts as a hit._