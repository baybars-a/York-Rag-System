"""Regression tests for the score-type-aware refusal gate.

A single float carried four different units through the pipeline. When the
adaptive / skip-reranker paths passed RRF scores to a gate whose threshold was
tuned for cross-encoder scores, the gate refused 100% of queries — the maximum
possible RRF score (2/61 ≈ 0.033) is an order of magnitude below the 0.3 cutoff.
"""
from __future__ import annotations

import pytest

from src.config.settings import settings
from src.llm.generator import gate_decision, gate_threshold_for
from src.retrieval.scored import ScoredChunk, ScoreType

MAX_RRF = 2.0 / (60 + 1)  # both retrievers rank the same chunk #1, at rrf_k=60


def _chunk(score: float, score_type: ScoreType) -> ScoredChunk:
    return ScoredChunk(
        text="answer text",
        metadata={"chunk_id": "test", "file_name": "policy.txt"},
        score=score,
        score_type=score_type,
    )


def test_rrf_scores_do_not_cause_universal_refusal():
    """The best possible RRF score must not be refused."""
    best_rrf = _chunk(MAX_RRF, ScoreType.RRF)
    refused, value = gate_decision([best_rrf])
    assert not refused, (
        f"Best possible RRF score {value:.4f} was refused — the gate is comparing "
        f"an RRF score against a cross-encoder threshold."
    )


def test_weak_rrf_score_is_still_refused():
    """The RRF gate must still discriminate, not degenerate to "always answer".

    The cutoff sits at half the maximum, i.e. exactly one retriever ranking the
    chunk #1. Anything weaker than that — a single retriever finding it further
    down — is refused.
    """
    weak = _chunk(1.0 / (60 + 5), ScoreType.RRF)  # one retriever, rank 4
    strong = _chunk(MAX_RRF, ScoreType.RRF)
    assert gate_decision([weak])[0] is True
    assert gate_decision([strong])[0] is False


def test_rrf_gate_boundary_is_one_retriever_at_rank_one():
    """The threshold is `<`, so scoring exactly at the cutoff answers."""
    at_cutoff = _chunk(1.0 / 61, ScoreType.RRF)
    assert gate_decision([at_cutoff])[0] is False


def test_cross_encoder_scores_gate_at_the_configured_threshold():
    assert gate_decision([_chunk(0.85, ScoreType.CROSS_ENCODER)])[0] is False
    assert gate_decision([_chunk(0.05, ScoreType.CROSS_ENCODER)])[0] is True


def test_gate_threshold_differs_by_score_type():
    ce = gate_threshold_for(ScoreType.CROSS_ENCODER)
    rrf = gate_threshold_for(ScoreType.RRF)
    assert ce == settings.confidence_threshold
    assert rrf < ce, "RRF threshold must live on the RRF scale, not the CE scale"
    assert 0 < rrf < MAX_RRF


def test_empty_chunks_refuse():
    refused, value = gate_decision([])
    assert refused is True
    assert value == 0.0


@pytest.mark.parametrize("score_type", list(ScoreType))
def test_every_score_type_has_a_reachable_threshold(score_type):
    """No score type may have a threshold its scale can never reach."""
    ceiling = MAX_RRF if score_type == ScoreType.RRF else 1.0
    assert gate_threshold_for(score_type) < ceiling
