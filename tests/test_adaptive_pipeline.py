"""Adaptive reranking / skip policies in RetrievalPipeline, with fake components.

These exercise the branching logic without loading any models or the index.
"""
from __future__ import annotations

import pytest

from src.config.settings import settings
from src.llm.generator import gate_decision
from src.retrieval.pipeline import RetrievalPipeline
from src.retrieval.scored import ScoredChunk, ScoreType


def _chunk(cid, file_name, score, score_type):
    return ScoredChunk(
        text=f"text {cid}",
        metadata={"chunk_id": cid, "file_name": file_name},
        score=score,
        score_type=score_type,
    )


def _bm(cid, file_name, score):
    return _chunk(cid, file_name, score, ScoreType.BM25)


def _vec(cid, file_name, score):
    return _chunk(cid, file_name, score, ScoreType.COSINE)


class _FakeBM25:
    is_ready = True

    def __init__(self, results):
        self._results = results

    def load(self):
        return True

    def query(self, q, top_k):
        return self._results[:top_k]


class _FakeVector:
    def __init__(self, results):
        self._results = results

    def query(self, q, top_k):
        return self._results[:top_k]

    def get_collection_count(self):
        return len(self._results)


class _FakeReranker:
    """Returns a fixed reordering with a controllable top-1 CE score."""

    def __init__(self, order, top_score):
        self._order = order
        self._top_score = top_score
        self.called = False

    def rerank(self, query, candidates, top_k):
        self.called = True
        by_id = {c.chunk_id: c for c in candidates}
        out = [
            by_id[cid].rescored(0.5, ScoreType.CROSS_ENCODER)
            for cid in self._order
            if cid in by_id
        ][:top_k]
        # Force the top-1 CE relevance for the trust decision.
        if out:
            out[0] = out[0].rescored(self._top_score, ScoreType.CROSS_ENCODER)
        return out


@pytest.fixture
def make_pipeline(monkeypatch):
    def _make(bm25_res, vec_res, rerank_order, ce_top):
        monkeypatch.setattr(RetrievalPipeline, "__init__", lambda self: None)
        p = RetrievalPipeline()
        p.bm25_index = _FakeBM25(bm25_res)
        p.vector_store = _FakeVector(vec_res)
        p.reranker = _FakeReranker(rerank_order, ce_top)
        return p

    return _make


def test_adaptive_keeps_rrf_order_when_ce_not_confident(make_pipeline, monkeypatch):
    monkeypatch.setattr(settings, "adaptive_rerank", True)
    monkeypatch.setattr(settings, "rerank_skip_on_agreement", False)
    monkeypatch.setattr(settings, "rerank_trust_threshold", 0.5)
    # BM25 and vector disagree on top doc; reranker would reorder but is not confident.
    bm25 = [_bm("a", "A.txt", 1.0), _bm("b", "B.txt", 0.7)]
    vec = [_vec("b", "B.txt", 0.6), _vec("a", "A.txt", 0.4)]
    p = make_pipeline(bm25, vec, rerank_order=["b", "a"], ce_top=0.1)
    res = p.retrieve("q", top_k_retrieve=10, top_k_rerank=6)
    fused_ids = [c.chunk_id for c in res["fused_results"]]
    final_ids = [c.chunk_id for c in res["final_chunks"]]
    assert final_ids == fused_ids  # low CE → RRF order retained
    assert p.reranker.called       # CE still ran (only its order was discarded)


def test_adaptive_uses_ce_order_when_confident(make_pipeline, monkeypatch):
    monkeypatch.setattr(settings, "adaptive_rerank", True)
    monkeypatch.setattr(settings, "rerank_skip_on_agreement", False)
    monkeypatch.setattr(settings, "rerank_trust_threshold", 0.5)
    bm25 = [_bm("a", "A.txt", 1.0), _bm("b", "B.txt", 0.7)]
    vec = [_vec("a", "A.txt", 0.6), _vec("b", "B.txt", 0.4)]
    p = make_pipeline(bm25, vec, rerank_order=["b", "a"], ce_top=0.95)
    res = p.retrieve("q", top_k_retrieve=10, top_k_rerank=6)
    assert [c.chunk_id for c in res["final_chunks"]][0] == "b"


def test_skip_on_agreement_bypasses_reranker(make_pipeline, monkeypatch):
    monkeypatch.setattr(settings, "rerank_skip_on_agreement", True)
    monkeypatch.setattr(settings, "adaptive_rerank", False)
    # Both retrievers rank the SAME doc first → agreement, skip CE.
    bm25 = [_bm("a", "A.txt", 1.0), _bm("b", "B.txt", 0.7)]
    vec = [_vec("a", "A.txt", 0.9), _vec("b", "B.txt", 0.4)]
    p = make_pipeline(bm25, vec, rerank_order=["b", "a"], ce_top=0.95)
    res = p.retrieve("q", top_k_retrieve=10, top_k_rerank=6)
    assert not p.reranker.called
    assert res["final_chunks"][0].chunk_id == "a"


def test_skip_on_agreement_does_not_refuse_everything(make_pipeline, monkeypatch):
    """The bug this whole score-type refactor exists for.

    Skipping the reranker leaves RRF scores in `final_chunks`. Gating those on
    the cross-encoder threshold refused 100% of queries.
    """
    monkeypatch.setattr(settings, "rerank_skip_on_agreement", True)
    monkeypatch.setattr(settings, "adaptive_rerank", False)
    bm25 = [_bm("a", "A.txt", 1.0)]
    vec = [_vec("a", "A.txt", 0.9)]
    p = make_pipeline(bm25, vec, rerank_order=["a"], ce_top=0.95)
    res = p.retrieve("q", top_k_retrieve=10, top_k_rerank=6)

    assert res["final_chunks"][0].score_type is ScoreType.RRF
    refused, _ = gate_decision(res["final_chunks"])
    assert not refused, "Perfect retriever agreement must not be refused"


def test_adaptive_fallback_keeps_rrf_answerable(make_pipeline, monkeypatch):
    """Same failure via the adaptive path: RRF scores must gate on the RRF scale."""
    monkeypatch.setattr(settings, "adaptive_rerank", True)
    monkeypatch.setattr(settings, "rerank_skip_on_agreement", False)
    monkeypatch.setattr(settings, "rerank_trust_threshold", 0.5)
    bm25 = [_bm("a", "A.txt", 1.0)]
    vec = [_vec("a", "A.txt", 0.9)]
    p = make_pipeline(bm25, vec, rerank_order=["a"], ce_top=0.1)
    res = p.retrieve("q", top_k_retrieve=10, top_k_rerank=6)

    assert res["final_chunks"][0].score_type is ScoreType.RRF
    assert not gate_decision(res["final_chunks"])[0]


def test_default_behaviour_unchanged_when_flags_off(make_pipeline, monkeypatch):
    monkeypatch.setattr(settings, "adaptive_rerank", False)
    monkeypatch.setattr(settings, "rerank_skip_on_agreement", False)
    bm25 = [_bm("a", "A.txt", 1.0), _bm("b", "B.txt", 0.7)]
    vec = [_vec("b", "B.txt", 0.6), _vec("a", "A.txt", 0.4)]
    p = make_pipeline(bm25, vec, rerank_order=["b", "a"], ce_top=0.2)
    res = p.retrieve("q", top_k_retrieve=10, top_k_rerank=6)
    assert [c.chunk_id for c in res["final_chunks"]] == ["b", "a"]
    assert all(
        c.score_type is ScoreType.CROSS_ENCODER for c in res["final_chunks"]
    )
    assert p.reranker.called
