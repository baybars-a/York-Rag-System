"""Tests for pure retrieval metrics used by the ablation benchmark."""
import math

from src.evaluation.retrieval_metrics import (
    aggregate,
    hit_rate_at_k,
    ndcg_at_k,
    recall_at_k,
    reciprocal_rank,
)

RANKED = ["a", "b", "c", "d", "e"]


def test_recall_hit_within_k():
    assert recall_at_k(RANKED, {"c"}, k=3) == 1.0
    assert recall_at_k(RANKED, {"c"}, k=2) == 0.0


def test_recall_multiple_relevant():
    # 2 of 2 relevant in top-4 → 1.0; only 1 of 2 in top-2 → 0.5
    assert recall_at_k(RANKED, {"a", "d"}, k=4) == 1.0
    assert recall_at_k(RANKED, {"a", "d"}, k=2) == 0.5


def test_reciprocal_rank():
    assert reciprocal_rank(RANKED, {"a"}) == 1.0          # rank 1
    assert reciprocal_rank(RANKED, {"c"}) == 1.0 / 3      # rank 3
    assert reciprocal_rank(RANKED, {"z"}) == 0.0          # absent
    assert reciprocal_rank(RANKED, {"c"}, k=2) == 0.0     # outside cutoff


def test_ndcg_perfect_vs_demoted():
    # Relevant item at rank 1 → ideal → nDCG 1.0
    assert ndcg_at_k(RANKED, {"a"}, k=5) == 1.0
    # Same single relevant item at rank 3 → DCG/IDCG = (1/log2 4)/(1/log2 2)
    expected = (1 / math.log2(4)) / (1 / math.log2(2))
    assert abs(ndcg_at_k(RANKED, {"c"}, k=5) - expected) < 1e-9


def test_ndcg_monotonic_in_rank():
    # Earlier relevant position must score >= later position
    early = ndcg_at_k(RANKED, {"b"}, k=5)
    late = ndcg_at_k(RANKED, {"e"}, k=5)
    assert early > late


def test_empty_relevant_is_zero():
    assert recall_at_k(RANKED, set(), k=5) == 0.0
    assert ndcg_at_k(RANKED, set(), k=5) == 0.0


def test_aggregate_averages_over_queries():
    ranked = [["a", "b"], ["b", "a"]]
    relevant = [{"a"}, {"a"}]
    out = aggregate(ranked, relevant, ks=[1, 2])
    assert out["n_queries"] == 2
    # recall@1: query1 hit (a@1), query2 miss (b@1) → 0.5
    assert out["recall@1"] == 0.5
    assert out["recall@2"] == 1.0
    # mrr@2: 1.0 and 0.5 → 0.75
    assert abs(out["mrr@2"] - 0.75) < 1e-9


def test_aggregate_empty():
    assert aggregate([], [], ks=[5]) == {"n_queries": 0}


# ── hit_rate_at_k ────────────────────────────────────────────────────────────
def test_hit_rate_is_binary():
    assert hit_rate_at_k(RANKED, {"c"}, k=3) == 1.0
    assert hit_rate_at_k(RANKED, {"c"}, k=2) == 0.0


def test_hit_rate_is_not_capped_by_label_set_size():
    """The reason hit-rate is the headline for document-level labels.

    `recall_at_k` divides by |relevant|, so expanding a label to every chunk of a
    source document caps it at k/|relevant| — a retriever that puts the right
    document at rank 1 still scores 0.05 against a 20-chunk document. Hit-rate
    asks the question we actually care about and is unaffected.
    """
    many_relevant = {f"chunk{i}" for i in range(20)} | {"a"}
    assert hit_rate_at_k(RANKED, many_relevant, k=5) == 1.0
    assert recall_at_k(RANKED, many_relevant, k=5) < 0.05


def test_hit_rate_empty_relevant_is_zero():
    assert hit_rate_at_k(RANKED, set(), k=5) == 0.0


def test_aggregate_reports_hit_rate():
    out = aggregate([["a", "b"], ["b", "a"]], [{"a"}, {"a"}], ks=[1, 2])
    assert out["hit_rate@1"] == 0.5
    assert out["hit_rate@2"] == 1.0
