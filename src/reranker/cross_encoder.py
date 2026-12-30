from __future__ import annotations

from collections.abc import Sequence

from scipy.special import expit

from src.config.settings import settings
from src.retrieval.scored import ScoredChunk, ScoreType
from src.utils.logger import get_logger

logger = get_logger(__name__)

_DEFAULT_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"


def _sigmoid(x: float) -> float:
    """Squash the ms-marco raw logit (≈ -10…+10) into [0, 1].

    This is a monotone *rescaling*, NOT a calibrated probability: a score of 0.7
    does not mean "relevant 70% of the time". Genuine calibration would require
    Platt scaling or isotonic regression fitted on held-out labels and validated
    with a reliability diagram plus ECE/Brier scores. `expit` is used instead of
    `math.exp` because it does not overflow on large negative logits.
    """
    return float(expit(x))


class CrossEncoderReranker:
    def __init__(self, model_name: str = _DEFAULT_MODEL) -> None:
        logger.info(f"Loading cross-encoder: {model_name}")
        from sentence_transformers import CrossEncoder

        # max_length=512 comfortably fits query (~50 tokens) + chunk (≤200 tokens,
        # see settings.chunk_size) + special tokens, so nothing is truncated.
        self.model = CrossEncoder(
            model_name,
            max_length=512,
            revision=settings.reranker_revision if model_name == _DEFAULT_MODEL else None,
        )

    def rerank(
        self,
        query: str,
        candidates: Sequence[ScoredChunk],
        top_k: int = 6,
    ) -> list[ScoredChunk]:
        if not candidates:
            return []

        pairs = [(query, c.text) for c in candidates]
        raw_scores = self.model.predict(pairs)

        scored = [
            c.rescored(_sigmoid(float(raw)), ScoreType.CROSS_ENCODER)
            for c, raw in zip(candidates, raw_scores, strict=True)
        ]
        scored.sort(key=lambda c: c.score, reverse=True)
        top = scored[:top_k]

        logger.info(
            f"Cross-encoder reranked {len(candidates)} → top {len(top)}",
            extra={"top_relevance_scores": [round(c.score, 4) for c in top]},
        )
        return top
