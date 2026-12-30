from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from src.retrieval.scored import ScoredChunk, ScoreType


def _key(chunk: ScoredChunk, stage: str, rank: int) -> str:
    """Fusion key for a chunk.

    Chunks without a `chunk_id` cannot be matched across retrievers, so they get
    a per-stage synthetic key that is guaranteed not to collide with a real id
    or with the other stage's synthetic keys.
    """
    return chunk.chunk_id or f"__{stage}_{rank}"


def rrf_fusion(
    bm25_results: Sequence[ScoredChunk],
    vector_results: Sequence[ScoredChunk],
    k: int = 60,
) -> list[ScoredChunk]:
    """
    Reciprocal Rank Fusion (RRF).

    Score(d) = Σ  1 / (k + rank(d))   for each ranked list containing d.

    k=60 is the standard constant from the original Cormack et al. (2009) paper.
    It dampens the outsized influence of rank-1 documents and helps surface
    documents that appear consistently across both retrieval systems.

    The maximum attainable score is 2/(k+1) ≈ 0.033 at k=60 — an RRF score is on
    a completely different scale from a cross-encoder score, which is why the
    result carries `ScoreType.RRF`.
    """
    scores: dict[str, float] = {}
    chunks: dict[str, ScoredChunk] = {}
    metas: dict[str, dict[str, Any]] = {}

    for stage, results in (("bm25", bm25_results), ("vec", vector_results)):
        for rank, chunk in enumerate(results):
            cid = _key(chunk, stage, rank)
            scores[cid] = scores.get(cid, 0.0) + 1.0 / (k + rank + 1)
            if cid not in chunks:
                chunks[cid] = chunk
                metas[cid] = dict(chunk.metadata)
            else:
                # Same chunk seen by both retrievers: merge rather than overwrite,
                # so a field present in only one retriever's metadata survives.
                for key, value in chunk.metadata.items():
                    metas[cid].setdefault(key, value)

    # Separate evidence from reciprocal votes, including agreement and fallback.
    cosines = {c.chunk_id: c.score for c in vector_results}
    for key, chunk in chunks.items():
        metas[key]["dense_evidence"] = cosines.get(chunk.chunk_id, -1.0)
    ordered = sorted(scores, key=lambda cid: scores[cid], reverse=True)
    return [
        ScoredChunk(
            text=chunks[cid].text,
            metadata=metas[cid],
            score=scores[cid],
            score_type=ScoreType.RRF,
            chunk_id=chunks[cid].chunk_id,
        )
        for cid in ordered
    ]
