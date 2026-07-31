"""Sanity tests for retrieval pipeline (mocked externals)."""
from __future__ import annotations

from unittest.mock import MagicMock, patch

from src.retrieval.scored import ScoredChunk, ScoreType


def _make_chunk(chunk_id: str, score: float = 0.9, score_type=ScoreType.CROSS_ENCODER):
    return ScoredChunk(
        text=f"Policy text for {chunk_id}",
        metadata={
            "chunk_id": chunk_id,
            "file_name": "policy.pdf",
            "page_number": 1,
            "section_id": "",
        },
        score=score,
        score_type=score_type,
    )


@patch("src.retrieval.pipeline.ChromaVectorStore")
@patch("src.retrieval.pipeline.BM25Index")
@patch("src.retrieval.pipeline.CrossEncoderReranker")
@patch("src.retrieval.pipeline.rewrite_query", return_value="rewritten query")
def test_pipeline_returns_expected_keys(mock_rw, mock_rerank_cls, mock_bm25_cls, mock_chroma_cls):
    mock_bm25 = MagicMock()
    mock_bm25.load.return_value = True
    mock_bm25.query.return_value = [
        _make_chunk("c1", score_type=ScoreType.BM25),
        _make_chunk("c2", score_type=ScoreType.BM25),
    ]
    mock_bm25_cls.return_value = mock_bm25

    mock_chroma = MagicMock()
    mock_chroma.query.return_value = [
        _make_chunk("c3", score_type=ScoreType.COSINE),
        _make_chunk("c4", score_type=ScoreType.COSINE),
    ]
    mock_chroma_cls.return_value = mock_chroma

    mock_reranker = MagicMock()
    mock_reranker.rerank.return_value = [_make_chunk("c1"), _make_chunk("c3")]
    mock_rerank_cls.return_value = mock_reranker

    from src.retrieval.pipeline import RetrievalPipeline

    pipeline = RetrievalPipeline()
    # use_rewriting is off by default; enable it so the mocked rewriter is exercised.
    result = pipeline.retrieve("What is the attendance policy?", use_rewriting=True)

    for key in (
        "original_query",
        "rewritten_query",
        "bm25_results",
        "vector_results",
        "fused_results",
        "reranked_results",
        "final_chunks",
        "confidence",
    ):
        assert key in result
    assert result["rewritten_query"] == "rewritten query"


@patch("src.retrieval.pipeline.ChromaVectorStore")
@patch("src.retrieval.pipeline.BM25Index")
@patch("src.retrieval.pipeline.CrossEncoderReranker")
def test_every_stage_labels_its_own_score_scale(mock_rerank_cls, mock_bm25_cls, mock_chroma_cls):
    mock_bm25 = MagicMock()
    mock_bm25.load.return_value = True
    mock_bm25.query.return_value = [_make_chunk("c1", score_type=ScoreType.BM25)]
    mock_bm25_cls.return_value = mock_bm25

    mock_chroma = MagicMock()
    mock_chroma.query.return_value = [_make_chunk("c2", score_type=ScoreType.COSINE)]
    mock_chroma_cls.return_value = mock_chroma

    mock_reranker = MagicMock()
    mock_reranker.rerank.return_value = [_make_chunk("c1")]
    mock_rerank_cls.return_value = mock_reranker

    from src.retrieval.pipeline import RetrievalPipeline

    res = RetrievalPipeline().retrieve("q")

    assert all(c.score_type is ScoreType.BM25 for c in res["bm25_results"])
    assert all(c.score_type is ScoreType.COSINE for c in res["vector_results"])
    assert all(c.score_type is ScoreType.RRF for c in res["fused_results"])
    assert all(c.score_type is ScoreType.CROSS_ENCODER for c in res["final_chunks"])
