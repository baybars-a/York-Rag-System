"""Tests for pure retrieval metrics used by the ablation benchmark."""
import math

from src.evaluation.retrieval_metrics import (
    recall_at_k,
    reciprocal_rank,
    ndcg_at_k,
    aggregate,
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
