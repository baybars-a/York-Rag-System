"""Tests for RRF fusion ordering."""
from __future__ import annotations

from src.retrieval.rrf_fusion import rrf_fusion
from src.retrieval.scored import ScoredChunk, ScoreType


def _make_results(ids: list, score_type: ScoreType = ScoreType.BM25, scores=None):
    if scores is None:
        scores = [1.0] * len(ids)
    return [
        ScoredChunk(
            text=f"doc_{cid}",
            metadata={"chunk_id": cid, "file_name": "f.pdf", "page_number": 1},
            score=s,
            score_type=score_type,
        )
        for cid, s in zip(ids, scores, strict=True)
    ]


def test_rrf_combines_both_lists():
    fused = rrf_fusion(
        _make_results(["a", "b", "c"]),
        _make_results(["d", "e", "f"], ScoreType.COSINE),
    )
    assert {c.chunk_id for c in fused} == {"a", "b", "c", "d", "e", "f"}


def test_rrf_boosts_overlapping_doc():
    # 'a' appears at rank-1 in both lists → should be ranked highest
    fused = rrf_fusion(
        _make_results(["a", "b", "c"]),
        _make_results(["a", "d", "e"], ScoreType.COSINE),
    )
    assert fused[0].chunk_id == "a"


def test_rrf_k_param():
    bm25 = _make_results(["a", "b"])
    vec = _make_results(["a", "c"], ScoreType.COSINE)
    assert rrf_fusion(bm25, vec, k=60)[0].chunk_id == "a"
    assert rrf_fusion(bm25, vec, k=1)[0].chunk_id == "a"


def test_rrf_score_monotone_with_rank():
    ids = [f"doc{i}" for i in range(10)]
    fused = rrf_fusion(_make_results(ids), _make_results(ids, ScoreType.COSINE))
    scores = [c.score for c in fused]
    assert scores == sorted(scores, reverse=True)


def test_rrf_output_is_typed_as_rrf():
    """Downstream (the refusal gate) depends on knowing this is the RRF scale."""
    fused = rrf_fusion(
        _make_results(["a"]), _make_results(["a"], ScoreType.COSINE)
    )
    assert all(c.score_type is ScoreType.RRF for c in fused)
    assert all(c.is_rrf_scored for c in fused)


def test_rrf_maximum_score_is_two_over_k_plus_one():
    """The ceiling that made a 0.3 refusal threshold refuse everything."""
    k = 60
    fused = rrf_fusion(
        _make_results(["a"]), _make_results(["a"], ScoreType.COSINE), k=k
    )
    assert abs(fused[0].score - 2.0 / (k + 1)) < 1e-12


def test_rrf_merges_metadata_instead_of_overwriting():
    """A field present in only one retriever's metadata must survive fusion."""
    bm25 = [
        ScoredChunk(
            text="doc",
            metadata={"chunk_id": "a", "file_name": "f.pdf", "bm25_only": "x"},
            score=1.0,
            score_type=ScoreType.BM25,
        )
    ]
    vec = [
        ScoredChunk(
            text="doc",
            metadata={"chunk_id": "a", "file_name": "f.pdf", "vector_only": "y"},
            score=0.9,
            score_type=ScoreType.COSINE,
        )
    ]
    meta = rrf_fusion(bm25, vec)[0].metadata
    assert meta["bm25_only"] == "x"
    assert meta["vector_only"] == "y"


def test_chunks_without_ids_do_not_collide_across_stages():
    """Synthetic keys must be per-stage, or unrelated chunks fuse into one."""
    bm25 = [ScoredChunk(text="bm", metadata={}, score=1.0, score_type=ScoreType.BM25)]
    vec = [ScoredChunk(text="ve", metadata={}, score=1.0, score_type=ScoreType.COSINE)]
    fused = rrf_fusion(bm25, vec)
    assert len(fused) == 2, "id-less chunks from different retrievers must stay distinct"
