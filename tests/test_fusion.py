"""Tests for RRF fusion ordering."""
import pytest
from src.retrieval.rrf_fusion import rrf_fusion


def _make_results(ids: list, scores: list | None = None):
    if scores is None:
        scores = [1.0] * len(ids)
    return [
        (f"doc_{cid}", {"chunk_id": cid, "file_name": "f.pdf", "page_number": 1}, s)
        for cid, s in zip(ids, scores)
    ]


def test_rrf_combines_both_lists():
    bm25 = _make_results(["a", "b", "c"])
    vec = _make_results(["d", "e", "f"])
    fused = rrf_fusion(bm25, vec)
    ids = [m["chunk_id"] for _, m, _ in fused]
    assert set(ids) == {"a", "b", "c", "d", "e", "f"}


def test_rrf_boosts_overlapping_doc():
    # 'a' appears at rank-1 in both lists → should be ranked highest
    bm25 = _make_results(["a", "b", "c"])
    vec = _make_results(["a", "d", "e"])
    fused = rrf_fusion(bm25, vec)
    top_id = fused[0][1]["chunk_id"]
    assert top_id == "a"


def test_rrf_k_param():
    bm25 = _make_results(["a", "b"])
    vec = _make_results(["a", "c"])
    fused_60 = rrf_fusion(bm25, vec, k=60)
    fused_1 = rrf_fusion(bm25, vec, k=1)
    # Both should rank 'a' first regardless of k
    assert fused_60[0][1]["chunk_id"] == "a"
    assert fused_1[0][1]["chunk_id"] == "a"


def test_rrf_score_monotone_with_rank():
    bm25 = _make_results([f"doc{i}" for i in range(10)])
    vec = _make_results([f"doc{i}" for i in range(10)])
    fused = rrf_fusion(bm25, vec)
    scores = [s for _, _, s in fused]
    assert scores == sorted(scores, reverse=True)
