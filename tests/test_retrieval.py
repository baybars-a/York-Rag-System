"""Sanity tests for retrieval pipeline (mocked externals)."""
import pytest
from unittest.mock import MagicMock, patch


def _make_chunk(chunk_id: str, score: float = 0.9):
    meta = {
        "chunk_id": chunk_id,
        "file_name": "policy.pdf",
        "page_number": 1,
        "section_id": "",
    }
    return (f"Policy text for {chunk_id}", meta, score)


@patch("src.retrieval.pipeline.ChromaVectorStore")
@patch("src.retrieval.pipeline.BM25Index")
@patch("src.retrieval.pipeline.CrossEncoderReranker")
@patch("src.retrieval.pipeline.rewrite_query", return_value="rewritten query")
def test_pipeline_returns_expected_keys(mock_rw, mock_rerank_cls, mock_bm25_cls, mock_chroma_cls):
    mock_bm25 = MagicMock()
    mock_bm25.load.return_value = True
    mock_bm25.query.return_value = [_make_chunk("c1"), _make_chunk("c2")]
    mock_bm25_cls.return_value = mock_bm25

    mock_chroma = MagicMock()
    mock_chroma.query.return_value = [_make_chunk("c3"), _make_chunk("c4")]
    mock_chroma_cls.return_value = mock_chroma

    mock_reranker = MagicMock()
    mock_reranker.rerank.return_value = [_make_chunk("c1"), _make_chunk("c3")]
    mock_rerank_cls.return_value = mock_reranker

    from src.retrieval.pipeline import RetrievalPipeline
    pipeline = RetrievalPipeline()
    result = pipeline.retrieve("What is the attendance policy?")

    assert "original_query" in result
    assert "rewritten_query" in result
    assert "bm25_results" in result
    assert "vector_results" in result
    assert "fused_results" in result
    assert "final_chunks" in result
    assert result["rewritten_query"] == "rewritten query"
