from typing import List, Tuple, Dict, Any


def rrf_fusion(
    bm25_results: List[Tuple[str, Dict[str, Any], float]],
    vector_results: List[Tuple[str, Dict[str, Any], float]],
    k: int = 60,
) -> List[Tuple[str, Dict[str, Any], float]]:
    """
    Reciprocal Rank Fusion (RRF).

    Score(d) = Σ  1 / (k + rank(d))   for each ranked list containing d.

    k=60 is the standard constant from the original Cormack et al. (2009) paper.
    It dampens the outsized influence of rank-1 documents and helps surface
    documents that appear consistently across both retrieval systems.
    """
    scores: Dict[str, float] = {}
    doc_map: Dict[str, Tuple[str, Dict[str, Any]]] = {}

    for rank, (doc, meta, _) in enumerate(bm25_results):
        cid = meta.get("chunk_id", f"bm25_{rank}")
        scores[cid] = scores.get(cid, 0.0) + 1.0 / (k + rank + 1)
        doc_map[cid] = (doc, meta)

    for rank, (doc, meta, _) in enumerate(vector_results):
        cid = meta.get("chunk_id", f"vec_{rank}")
        scores[cid] = scores.get(cid, 0.0) + 1.0 / (k + rank + 1)
        doc_map[cid] = (doc, meta)

    sorted_ids = sorted(scores, key=lambda cid: scores[cid], reverse=True)
    return [(doc_map[cid][0], doc_map[cid][1], scores[cid]) for cid in sorted_ids]
