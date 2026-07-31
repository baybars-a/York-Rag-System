"""Tests for strict refusal logic in the generator.

Every test patches `_client`: an unpatched test would try to reach a live Ollama
server and hang until the socket timed out rather than failing fast.
"""
from __future__ import annotations

from unittest.mock import MagicMock, patch

from src.llm.generator import REFUSAL_MESSAGE, generate_answer, reconcile_refusal
from src.retrieval.scored import ScoredChunk, ScoreType


def _chunk(text: str, score: float, chunk_id: str = "c1") -> ScoredChunk:
    return ScoredChunk(
        text=text,
        metadata={
            "chunk_id": chunk_id,
            "file_name": "f.pdf",
            "page_number": 1,
            "section_id": "",
        },
        score=score,
        score_type=ScoreType.CROSS_ENCODER,
    )


@patch("src.llm.generator._client")
def test_refusal_on_empty_chunks(mock_client):
    result = generate_answer("What is the GPA policy?", chunks=[])
    assert result["refused"] is True
    assert result["answer"] == REFUSAL_MESSAGE
    assert result["sources"] == []
    mock_client.chat.completions.create.assert_not_called()


@patch("src.llm.generator._client")
def test_refusal_on_low_confidence(mock_client):
    result = generate_answer(
        "Anything?", chunks=[_chunk("Some text", 0.05)], confidence_threshold=0.3
    )
    assert result["refused"] is True
    assert result["answer"] == REFUSAL_MESSAGE
    mock_client.chat.completions.create.assert_not_called()


@patch("src.llm.generator._client")
def test_answer_on_high_confidence(mock_client):
    mock_resp = MagicMock()
    mock_resp.choices[0].message.content = (
        "The GPA requirement is 2.0. [Source: policy.pdf, page 1, chunk_0]"
    )
    mock_client.chat.completions.create.return_value = mock_resp

    result = generate_answer(
        "What is the GPA requirement?",
        chunks=[
            _chunk("GPA requirement is 2.0 to remain in good standing.", 0.92, "chunk_0")
        ],
        confidence_threshold=0.3,
    )

    assert result["refused"] is False
    assert "GPA" in result["answer"]
    assert len(result["sources"]) == 1


@patch("src.llm.generator._client")
def test_confidence_boundary_refuses_below_threshold(mock_client):
    """Strictly below the threshold refuses; the LLM is never called."""
    result = generate_answer(
        "Q?", chunks=[_chunk("text", 0.2999)], confidence_threshold=0.3
    )
    assert result["refused"] is True
    mock_client.chat.completions.create.assert_not_called()


@patch("src.llm.generator._client")
def test_confidence_boundary_answers_exactly_at_threshold(mock_client):
    """The comparison is `<`, so a score exactly at the threshold answers."""
    mock_resp = MagicMock()
    mock_resp.choices[0].message.content = "An answer. [Source: f.pdf, page 1, c1]"
    mock_client.chat.completions.create.return_value = mock_resp

    result = generate_answer("Q?", chunks=[_chunk("text", 0.3)], confidence_threshold=0.3)
    assert result["refused"] is False
    mock_client.chat.completions.create.assert_called_once()


@patch("src.llm.generator._client")
def test_model_refusal_is_respected_even_when_the_gate_opens(mock_client):
    """Gate open + model refusing must not be reported as a grounded answer."""
    mock_resp = MagicMock()
    mock_resp.choices[0].message.content = REFUSAL_MESSAGE
    mock_client.chat.completions.create.return_value = mock_resp

    result = generate_answer("Q?", chunks=[_chunk("unrelated text", 0.95)])
    assert result["refused"] is True
    assert result["decided_by"] == "model"
    assert result["sources"] == []


def test_reconcile_refusal_precedence():
    assert reconcile_refusal(True, "anything") == (True, REFUSAL_MESSAGE, "gate")
    assert reconcile_refusal(False, "A real answer.") == (
        False,
        "A real answer.",
        "model",
    )
    refused, _, by = reconcile_refusal(False, f"  {REFUSAL_MESSAGE}  ")
    assert refused is True
    assert by == "model"
