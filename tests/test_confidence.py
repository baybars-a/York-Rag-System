"""Unit tests for the adaptive confidence-gated retrieval primitives."""
from __future__ import annotations

from src.config.settings import settings
from src.retrieval import confidence as conf
from src.retrieval.scored import ScoredChunk, ScoreType
from src.retrieval.utils import compute_agreement, top_doc_agreement


def _c(cid, fname, score, score_type=ScoreType.CROSS_ENCODER, text=None):
    meta: dict = {"chunk_id": cid}
    if fname is not None:
        meta["file_name"] = fname
    return ScoredChunk(
        text=text or f"text {cid}", metadata=meta, score=score, score_type=score_type
    )


def _row(bm25_file, vec_file, vec_sim, ce, rrf):
    """Minimal pipeline-result stub for signal extraction."""
    return {
        "bm25_results": [_c("b", bm25_file, 0.0, ScoreType.BM25)],
        "vector_results": [_c("v", vec_file, vec_sim, ScoreType.COSINE)],
        "fused_results": [_c("v", vec_file, rrf, ScoreType.RRF)],
        "reranked_results": [_c("v", vec_file, ce, ScoreType.CROSS_ENCODER)],
        "final_chunks": [_c("v", vec_file, ce, ScoreType.CROSS_ENCODER)],
    }


# ── extract_signals ──────────────────────────────────────────────────────────
def test_extract_signals_basic():
    s = conf.extract_signals(_row("A.txt", "A.txt", 0.8, 0.42, 0.03))
    assert s["ce_top1"] == 0.42
    assert s["vec_top1"] == 0.8
    assert s["rrf_top1"] == 0.03
    assert s["agreement"] == 1.0  # both retrievers rank file A first


def test_extract_signals_disagreement():
    s = conf.extract_signals(_row("A.txt", "B.txt", 0.5, 0.1, 0.02))
    assert s["agreement"] == 0.0


def test_extract_signals_empty():
    s = conf.extract_signals({})
    assert s == {"ce_top1": 0.0, "vec_top1": 0.0, "rrf_top1": 0.0, "agreement": 0.0}


def test_extract_signals_never_reports_an_rrf_score_as_ce_top1():
    """When the reranker is skipped, ce_top1 must be 0.0 — not an RRF score.

    Reporting 0.033 as "cross-encoder confidence" would feed the calibration
    driver values from a different scale entirely.
    """
    result = {
        "bm25_results": [_c("a", "A.txt", 0.9, ScoreType.BM25)],
        "vector_results": [_c("a", "A.txt", 0.8, ScoreType.COSINE)],
        "fused_results": [_c("a", "A.txt", 0.0328, ScoreType.RRF)],
        "reranked_results": [_c("a", "A.txt", 0.0328, ScoreType.RRF)],
        "final_chunks": [_c("a", "A.txt", 0.0328, ScoreType.RRF)],
    }
    s = conf.extract_signals(result)
    assert s["ce_top1"] == 0.0
    assert s["rrf_top1"] == 0.0328


# ── agreement ────────────────────────────────────────────────────────────────
def test_missing_file_names_do_not_count_as_agreement():
    """Two unknown file names compared equal and were scored as agreement."""
    bm25 = [_c("a", None, 0.9, ScoreType.BM25)]
    vec = [_c("b", None, 0.8, ScoreType.COSINE)]
    assert top_doc_agreement(bm25, vec) == 0.0
    assert compute_agreement(bm25, vec) == 0.0


def test_agreement_on_shared_files():
    bm25 = [_c("a", "A.txt", 0.9, ScoreType.BM25), _c("b", "B.txt", 0.5, ScoreType.BM25)]
    vec = [_c("c", "A.txt", 0.8, ScoreType.COSINE), _c("d", "C.txt", 0.4, ScoreType.COSINE)]
    assert top_doc_agreement(bm25, vec) == 1.0
    # {A} ∩ {A} over {A, B, C} → 1/3
    assert abs(compute_agreement(bm25, vec) - 1 / 3) < 1e-12


def test_agreement_is_zero_on_empty_lists():
    assert top_doc_agreement([], []) == 0.0
    assert compute_agreement([], [_c("a", "A.txt", 0.1, ScoreType.COSINE)]) == 0.0


def test_agreement_does_not_fall_back_to_chunk_id():
    """Falling back to chunk_id conflates chunk identity with document grouping."""
    bm25 = [_c("same-id", None, 0.9, ScoreType.BM25)]
    vec = [_c("same-id", None, 0.9, ScoreType.COSINE)]
    assert top_doc_agreement(bm25, vec) == 0.0


# ── evaluate_gate / calibrate_threshold ──────────────────────────────────────
def test_evaluate_gate_counts():
    values = [0.9, 0.1, 0.8, 0.2]
    labels = [True, True, False, False]
    m = conf.evaluate_gate(values, labels, threshold=0.5)
    assert m.in_scope_answer_rate == 0.5
    assert m.out_of_scope_refusal_rate == 0.5


def test_calibrate_threshold_perfectly_separable():
    values = [0.9, 0.8, 0.85, 0.1, 0.2, 0.15]
    labels = [True, True, True, False, False, False]
    m = conf.calibrate_threshold(values, labels)
    assert m.youden_j == 1.0
    assert m.in_scope_answer_rate == 1.0
    assert m.out_of_scope_refusal_rate == 1.0
    assert 0.2 < m.threshold < 0.8


def test_or_gate_recovers_when_second_signal_helps():
    ce = [0.05, 0.02, 0.9, 0.01, 0.03]
    vec = [0.85, 0.80, 0.1, 0.2, 0.15]
    labels = [True, True, True, False, False]
    or_m = conf.calibrate_or_gate(ce, vec, labels)
    assert or_m.in_scope_answer_rate == 1.0
    assert or_m.out_of_scope_refusal_rate == 1.0


# ── stratified_folds ─────────────────────────────────────────────────────────
def test_stratified_folds_preserve_balance_and_cover_all():
    labels = [True] * 6 + [False] * 6
    folds = conf.stratified_folds(labels, 3)
    assert len(folds) == 3
    covered = sorted(i for f in folds for i in f)
    assert covered == list(range(12))
    for f in folds:
        assert sum(labels[i] for i in f) == 2


# ── adaptive_order / should_skip_reranker ────────────────────────────────────
def test_adaptive_order_trusts_ce_when_confident():
    fused = ["a", "b", "c"]
    rerank = ["c", "a", "b"]
    assert conf.adaptive_order(fused, rerank, ce_top1=0.9, trust_threshold=0.5) == rerank
    assert conf.adaptive_order(fused, rerank, ce_top1=0.1, trust_threshold=0.5) == fused


def test_should_skip_reranker_requires_agreement_and_strength():
    assert conf.should_skip_reranker(agreement=1.0, rrf_top1=0.04, skip_rrf_threshold=0.03)
    assert not conf.should_skip_reranker(agreement=0.0, rrf_top1=0.04, skip_rrf_threshold=0.03)
    assert not conf.should_skip_reranker(agreement=1.0, rrf_top1=0.01, skip_rrf_threshold=0.03)


def test_should_skip_reranker_tolerates_float_error_at_the_maximum():
    """rrf_top1 is a sum of reciprocals; exact `>=` against 2/(k+1) can miss."""
    t = settings.skip_rrf_threshold
    exact = 1.0 / (settings.rrf_k + 1) + 1.0 / (settings.rrf_k + 1)
    assert conf.should_skip_reranker(1.0, exact, t)


# ── explain_retrieval ────────────────────────────────────────────────────────
def test_explain_retrieval_joins_all_stages():
    result = {
        "bm25_results": [
            _c("a", "A.txt", 3.1, ScoreType.BM25),
            _c("b", "B.txt", 2.0, ScoreType.BM25),
        ],
        "vector_results": [
            _c("b", "B.txt", 0.71, ScoreType.COSINE),
            _c("a", "A.txt", 0.55, ScoreType.COSINE),
        ],
        "fused_results": [
            _c("a", "A.txt", 0.032, ScoreType.RRF),
            _c("b", "B.txt", 0.031, ScoreType.RRF),
        ],
        "reranked_results": [_c("b", "B.txt", 0.88), _c("a", "A.txt", 0.12)],
        "final_chunks": [_c("b", "B.txt", 0.88), _c("a", "A.txt", 0.12)],
    }
    rows = conf.explain_retrieval(result)
    assert [r["chunk_id"] for r in rows] == ["b", "a"]
    top = rows[0]
    assert top["rank"] == 1
    assert top["bm25_rank"] == 2
    assert top["vector_rank"] == 1
    assert top["vector_similarity"] == 0.71
    assert top["cross_encoder_score"] == 0.88
    assert "cross-encoder 88%" in top["why"]
    assert "vector #1" in top["why"]


def test_explain_retrieval_handles_chunk_missing_from_a_stage():
    result = {
        "bm25_results": [_c("a", "A.txt", 3.0, ScoreType.BM25)],
        "vector_results": [_c("z", "Z.txt", 0.6, ScoreType.COSINE)],
        "fused_results": [
            _c("z", "Z.txt", 0.016, ScoreType.RRF),
            _c("a", "A.txt", 0.016, ScoreType.RRF),
        ],
        "reranked_results": [_c("z", "Z.txt", 0.4)],
        "final_chunks": [_c("z", "Z.txt", 0.4)],
    }
    row = conf.explain_retrieval(result)[0]
    assert row["bm25_rank"] is None
    assert row["vector_rank"] == 1
    assert "BM25" not in row["why"]


def test_explain_retrieval_omits_cross_encoder_column_when_it_was_skipped():
    result = {
        "bm25_results": [_c("a", "A.txt", 0.9, ScoreType.BM25)],
        "vector_results": [_c("a", "A.txt", 0.8, ScoreType.COSINE)],
        "fused_results": [_c("a", "A.txt", 0.032, ScoreType.RRF)],
        "reranked_results": [_c("a", "A.txt", 0.032, ScoreType.RRF)],
        "final_chunks": [_c("a", "A.txt", 0.032, ScoreType.RRF)],
    }
    row = conf.explain_retrieval(result)[0]
    assert row["cross_encoder_score"] is None
    assert "cross-encoder" not in row["why"]
