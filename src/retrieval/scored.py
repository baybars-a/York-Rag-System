"""Typed retrieval scores.

Every stage of the pipeline produces a `float` score, but the *units* differ by
stage and are not comparable:

    BM25            [0, 1]        normalised by the query's max score
    COSINE          [-1, 1]       true cosine similarity
    RRF             [0, 2/(k+1)]  ≈ [0, 0.033] at the default k=60
    CROSS_ENCODER   [0, 1]        sigmoid of the ms-marco logit

Passing a bare float between stages loses that information. A refusal gate
comparing an RRF score against a 0.3 threshold refuses every query, because the
best attainable RRF score is 0.033. `ScoredChunk` makes the unit explicit so a
consumer can never silently compare across scales.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class ScoreType(Enum):
    BM25 = "bm25"
    COSINE = "cosine"
    RRF = "rrf"
    CROSS_ENCODER = "cross_encoder"


@dataclass(frozen=True)
class ScoredChunk:
    """A chunk with a typed score — the score's semantics are explicit."""

    text: str
    metadata: dict[str, Any] = field(default_factory=dict)
    score: float = 0.0
    score_type: ScoreType = ScoreType.CROSS_ENCODER
    chunk_id: str = ""

    def __post_init__(self) -> None:
        if not self.chunk_id:
            object.__setattr__(
                self, "chunk_id", str(self.metadata.get("chunk_id", ""))
            )

    # ── Convenience ───────────────────────────────────────────────────────
    @property
    def file_name(self) -> str | None:
        """Canonical source-file identifier, or None when unknown."""
        return self.metadata.get("file_name") or None

    @property
    def is_cross_encoder_scored(self) -> bool:
        return self.score_type == ScoreType.CROSS_ENCODER

    @property
    def is_rrf_scored(self) -> bool:
        return self.score_type == ScoreType.RRF

    def rescored(self, score: float, score_type: ScoreType) -> ScoredChunk:
        """Same chunk, new score on a new scale."""
        return ScoredChunk(
            text=self.text,
            metadata=self.metadata,
            score=score,
            score_type=score_type,
            chunk_id=self.chunk_id,
        )
