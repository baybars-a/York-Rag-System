import math
from typing import List, Tuple, Dict, Any

from sentence_transformers import CrossEncoder

from src.utils.logger import get_logger

logger = get_logger(__name__)

_DEFAULT_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"


def _sigmoid(x: float) -> float:
    """Map ms-marco raw logit (≈ -10…+10) to a calibrated [0, 1] relevance probability."""
    return 1.0 / (1.0 + math.exp(-x))


class CrossEncoderReranker:
    def __init__(self, model_name: str = _DEFAULT_MODEL):
        logger.info(f"Loading cross-encoder: {model_name}")
        self.model = CrossEncoder(model_name, max_length=512)

    def rerank(
        self,
        query: str,
        candidates: List[Tuple[str, Dict[str, Any], float]],
        top_k: int = 6,
    ) -> List[Tuple[str, Dict[str, Any], float]]:
        if not candidates:
            return []

        pairs = [(query, doc) for doc, _, _ in candidates]
        raw_scores = self.model.predict(pairs)

        # Apply sigmoid so scores are proper [0,1] relevance probabilities.
        # This is critical: the refusal gate and UI both consume this value,
        # and a raw logit is unbounded — a 0.3 threshold on a logit is meaningless.
        scored = [
            (candidates[i][0], candidates[i][1], _sigmoid(float(raw_scores[i])))
            for i in range(len(candidates))
        ]
        scored.sort(key=lambda x: x[2], reverse=True)
        top = scored[:top_k]

        logger.info(
            f"Cross-encoder reranked {len(candidates)} → top {len(top)}",
            extra={"top_relevance_scores": [round(s[2], 4) for s in top]},
        )
        return top
