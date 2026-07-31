"""
Pure retrieval-quality metrics for ablation benchmarking.

All functions operate on *ranked lists of chunk_ids* and a set of
*relevant chunk_ids* (the ground truth). They have no I/O and no model
dependencies, so they are fast and unit-testable in isolation.

Convention: `ranked` is ordered best-first (rank 1 = index 0).
"""
from __future__ import annotations

import math
from collections.abc import Iterable, Sequence


def recall_at_k(ranked: Sequence[str], relevant: set[str], k: int) -> float:
    """Fraction of relevant items found in the top-k.

    With a single relevant item this is a 0/1 hit@k.

    CAUTION with document-level labels. When `relevant` is every chunk of a
    source document, this metric is capped at `k / len(relevant)` — with ~14
    chunks per document, recall@5 can never exceed 0.36 no matter how good the
    retriever is. It also penalises a retriever for *not* returning 14 chunks of
    the same document, which is the opposite of what we want. Use
    `hit_rate_at_k` as the headline for that label style.
    """
    if not relevant:
        return 0.0
    top = set(ranked[:k])
    return len(top & relevant) / len(relevant)


def hit_rate_at_k(ranked: Sequence[str], relevant: set[str], k: int) -> float:
    """1.0 if *any* relevant item appears in the top-k, else 0.0.

    The right question for document-level known-item retrieval: "did a chunk from
    the correct policy surface at all?" — not "what fraction of that policy's
    chunks surfaced?".
    """
    if not relevant:
        return 0.0
    return 1.0 if any(cid in relevant for cid in ranked[:k]) else 0.0


def reciprocal_rank(ranked: Sequence[str], relevant: set[str], k: int | None = None) -> float:
    """1 / rank of the first relevant item (0 if none in the cutoff)."""
    limit = len(ranked) if k is None else k
    for idx, cid in enumerate(ranked[:limit]):
        if cid in relevant:
            return 1.0 / (idx + 1)
    return 0.0


def ndcg_at_k(ranked: Sequence[str], relevant: set[str], k: int) -> float:
    """Normalised DCG with binary relevance.

    DCG = Σ rel_i / log2(i + 2). IDCG is the DCG of the ideal ranking
    (all relevant items first), capped at k."""
    if not relevant:
        return 0.0
    dcg = 0.0
    for idx, cid in enumerate(ranked[:k]):
        if cid in relevant:
            dcg += 1.0 / math.log2(idx + 2)
    ideal_hits = min(len(relevant), k)
    idcg = sum(1.0 / math.log2(i + 2) for i in range(ideal_hits))
    return dcg / idcg if idcg > 0 else 0.0


def aggregate(
    per_query_ranked: Iterable[Sequence[str]],
    per_query_relevant: Iterable[set[str]],
    ks: Sequence[int],
) -> dict:
    """Average each metric over a set of queries.

    Returns {"hit_rate@k": ..., "recall@k": ..., "mrr@k": ..., "ndcg@k": ...,
    "n_queries": N}."""
    ranked_lists: list[Sequence[str]] = list(per_query_ranked)
    relevant_sets: list[set[str]] = list(per_query_relevant)
    n = len(ranked_lists)
    if n == 0:
        return {"n_queries": 0}

    out: dict = {"n_queries": n}
    for k in ks:
        out[f"hit_rate@{k}"] = sum(
            hit_rate_at_k(r, rel, k) for r, rel in zip(ranked_lists, relevant_sets, strict=True)
        ) / n
        out[f"recall@{k}"] = sum(
            recall_at_k(r, rel, k) for r, rel in zip(ranked_lists, relevant_sets, strict=True)
        ) / n
        out[f"mrr@{k}"] = sum(
            reciprocal_rank(r, rel, k) for r, rel in zip(ranked_lists, relevant_sets, strict=True)
        ) / n
        out[f"ndcg@{k}"] = sum(
            ndcg_at_k(r, rel, k) for r, rel in zip(ranked_lists, relevant_sets, strict=True)
        ) / n
    return out
