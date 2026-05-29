from typing import List, Tuple, Dict, Any

from sentence_transformers import CrossEncoder

from src.utils.logger import get_logger

logger = get_logger(__name__)

_DEFAULT_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"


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

        scored = [
            (candidates[i][0], candidates[i][1], float(raw_scores[i]))
            for i in range(len(candidates))
        ]
        scored.sort(key=lambda x: x[2], reverse=True)
        top = scored[:top_k]

        logger.info(
            f"Cross-encoder reranked {len(candidates)} → top {len(top)}",
            extra={"top_scores": [round(s[2], 4) for s in top]},
        )
        return top
