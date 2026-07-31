"""Adaptive confidence-gated retrieval — signals, calibration, and policies.

Measured findings that motivated this module (see data/eval/error_analysis.md and
the ablation on the hand-written set):

  * The fixed refusal gate trusts only the cross-encoder's top-1 score. On
    paraphrased queries the cross-encoder assigns near-zero relevance even when
    the correct chunk is retrieved, so a fixed 0.3 gate rejects answerable
    questions.
  * The cross-encoder *lowers* recall on paraphrased queries: it confidently
    demotes the relevant chunk.

Two ideas followed, and this module implements the pure, testable core of both:

  1. Multi-signal gate. Instead of gating on the cross-encoder alone, answer when
     the cross-encoder is confident OR the (paraphrase-robust) vector retriever is
     confident. Thresholds are fitted on labelled data, not guessed.

  2. Adaptive reranking. Trust the cross-encoder's order only when its top score
     clears a fitted "trust" threshold; otherwise keep the RRF order. Optionally
     skip the cross-encoder entirely when both retrievers already agree on the top
     document.

Both were evaluated and both are OFF by default — see the "Negative Results"
section of the README. Everything here is pure (no I/O, no models) so it is fast
and unit-testable. The driver that runs the pipeline and cross-validates
thresholds lives in scripts/calibrate_gate.py.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from src.retrieval.scored import ScoredChunk, ScoreType
from src.retrieval.utils import top_doc_agreement


# ── Signal extraction ────────────────────────────────────────────────────────
def extract_signals(result: dict[str, Any]) -> dict[str, float]:
    """Derive gate/rerank confidence signals from one pipeline result.

    Signals (all "higher = more confident"):
      ce_top1    cross-encoder rescaled relevance of the reranked top chunk.
                 0.0 when no cross-encoder ran — an RRF score must never be
                 reported here, the two are on incomparable scales.
      vec_top1   cosine similarity of the best pure-vector hit — robust to
                 paraphrase, where the cross-encoder is weak.
      rrf_top1   top Reciprocal-Rank-Fusion score (hybrid agreement magnitude).
      agreement  1.0 if BM25 and vector rank the *same source document* first,
                 else 0.0 — a cheap, model-free "both retrievers agree" flag.
    """
    reranked: Sequence[ScoredChunk] = result.get("reranked_results") or []
    vec: Sequence[ScoredChunk] = result.get("vector_results") or []
    bm25: Sequence[ScoredChunk] = result.get("bm25_results") or []
    fused: Sequence[ScoredChunk] = result.get("fused_results") or []

    ce_top1 = 0.0
    if reranked and reranked[0].score_type == ScoreType.CROSS_ENCODER:
        ce_top1 = float(reranked[0].score)

    return {
        "ce_top1": ce_top1,
        "vec_top1": float(vec[0].score) if vec else 0.0,
        "rrf_top1": float(fused[0].score) if fused else 0.0,
        "agreement": top_doc_agreement(bm25, vec),
    }


# ── Gate evaluation ──────────────────────────────────────────────────────────
@dataclass
class GateMetrics:
    threshold: float
    in_scope_answer_rate: float   # TPR: answered / in-scope   (want high)
    out_of_scope_refusal_rate: float  # TNR: refused / out-of-scope (want high)
    balanced_accuracy: float
    youden_j: float               # TPR + TNR - 1

    def as_dict(self) -> dict[str, float]:
        return {
            "threshold": round(self.threshold, 4),
            "in_scope_answer_rate": round(self.in_scope_answer_rate, 4),
            "out_of_scope_refusal_rate": round(self.out_of_scope_refusal_rate, 4),
            "balanced_accuracy": round(self.balanced_accuracy, 4),
            "youden_j": round(self.youden_j, 4),
        }


def evaluate_gate(
    values: Sequence[float], labels: Sequence[bool], threshold: float
) -> GateMetrics:
    """Score a single-signal gate: answer iff value >= threshold.

    `labels[i]` is True when the query *should be answered* (in-scope)."""
    tp = fn = tn = fp = 0
    for v, should_answer in zip(values, labels, strict=True):
        answered = v >= threshold
        if should_answer:
            tp += answered
            fn += not answered
        else:
            fp += answered
            tn += not answered
    tpr = tp / (tp + fn) if (tp + fn) else 0.0
    tnr = tn / (tn + fp) if (tn + fp) else 0.0
    return GateMetrics(
        threshold=threshold,
        in_scope_answer_rate=tpr,
        out_of_scope_refusal_rate=tnr,
        balanced_accuracy=(tpr + tnr) / 2.0,
        youden_j=tpr + tnr - 1.0,
    )


def _candidate_thresholds(values: Sequence[float]) -> list[float]:
    """Midpoints between sorted unique values, plus the extremes."""
    uniq = sorted(set(values))
    if not uniq:
        return [0.0]
    # Pairwise over a list and its own tail — lengths differ by one by design.
    mids = [(a + b) / 2.0 for a, b in zip(uniq, uniq[1:], strict=False)]
    return [uniq[0] - 1e-6, *mids, uniq[-1] + 1e-6]


def calibrate_threshold(values: Sequence[float], labels: Sequence[bool]) -> GateMetrics:
    """Pick the threshold maximising Youden's J (ties → higher answer rate)."""
    best: GateMetrics | None = None
    for t in _candidate_thresholds(values):
        m = evaluate_gate(values, labels, t)
        if best is None or (m.youden_j, m.in_scope_answer_rate) > (
            best.youden_j,
            best.in_scope_answer_rate,
        ):
            best = m
    if best is None:
        raise ValueError("No candidate threshold could be evaluated (empty input).")
    return best


# ── OR-rule gate: answer if ce_top1 >= t_ce OR vec_top1 >= t_vec ──────────────
@dataclass
class OrGateMetrics(GateMetrics):
    t_ce: float = 0.0
    t_vec: float = 0.0

    def as_dict(self) -> dict[str, float]:
        d = super().as_dict()
        d.pop("threshold", None)
        d["t_ce"] = round(self.t_ce, 4)
        d["t_vec"] = round(self.t_vec, 4)
        return d


def evaluate_or_gate(
    ce: Sequence[float],
    vec: Sequence[float],
    labels: Sequence[bool],
    t_ce: float,
    t_vec: float,
) -> OrGateMetrics:
    tp = fn = tn = fp = 0
    for c, v, should_answer in zip(ce, vec, labels, strict=True):
        answered = (c >= t_ce) or (v >= t_vec)
        if should_answer:
            tp += answered
            fn += not answered
        else:
            fp += answered
            tn += not answered
    tpr = tp / (tp + fn) if (tp + fn) else 0.0
    tnr = tn / (tn + fp) if (tn + fp) else 0.0
    return OrGateMetrics(
        threshold=float("nan"),
        in_scope_answer_rate=tpr,
        out_of_scope_refusal_rate=tnr,
        balanced_accuracy=(tpr + tnr) / 2.0,
        youden_j=tpr + tnr - 1.0,
        t_ce=t_ce,
        t_vec=t_vec,
    )


def calibrate_or_gate(
    ce: Sequence[float], vec: Sequence[float], labels: Sequence[bool]
) -> OrGateMetrics:
    best: OrGateMetrics | None = None
    for t_ce in _candidate_thresholds(ce):
        for t_vec in _candidate_thresholds(vec):
            m = evaluate_or_gate(ce, vec, labels, t_ce, t_vec)
            if best is None or (m.youden_j, m.in_scope_answer_rate) > (
                best.youden_j,
                best.in_scope_answer_rate,
            ):
                best = m
    if best is None:
        raise ValueError("No candidate threshold pair could be evaluated (empty input).")
    return best


# ── Stratified k-fold cross-validation ───────────────────────────────────────
def stratified_folds(labels: Sequence[bool], n_folds: int) -> list[list[int]]:
    """Index folds preserving the positive/negative ratio in each fold."""
    pos = [i for i, y in enumerate(labels) if y]
    neg = [i for i, y in enumerate(labels) if not y]
    folds: list[list[int]] = [[] for _ in range(n_folds)]
    for group in (pos, neg):
        for j, idx in enumerate(group):
            folds[j % n_folds].append(idx)
    return folds


# ── Adaptive reranking policy ────────────────────────────────────────────────
def adaptive_order(
    fused_ids: Sequence[str],
    reranked_ids: Sequence[str],
    ce_top1: float,
    trust_threshold: float,
) -> list[str]:
    """Use the cross-encoder order only when it is confident; else keep RRF order.

    This is the recall-preserving half of adaptive reranking: on paraphrased
    queries the cross-encoder demotes the answer, so we fall back to the fused
    order unless the cross-encoder clears `trust_threshold`."""
    return list(reranked_ids if ce_top1 >= trust_threshold else fused_ids)


def should_skip_reranker(
    agreement: float, rrf_top1: float, skip_rrf_threshold: float
) -> bool:
    """Latency optimisation: skip the cross-encoder when both retrievers already
    agree on the top document strongly enough. No model call is needed.

    The epsilon absorbs float error: `rrf_top1` is a sum of reciprocals and
    `skip_rrf_threshold` is 2/(k+1), so the "exactly at the maximum" case would
    otherwise fail an exact `>=` comparison.
    """
    return agreement >= 1.0 and rrf_top1 >= (skip_rrf_threshold - 1e-9)


# ── Explainability ───────────────────────────────────────────────────────────
def _rank_map(items: Sequence[ScoredChunk]) -> dict[str, tuple[int, float]]:
    """chunk_id -> (1-based rank, stage score) for one stage's ranked list."""
    out: dict[str, tuple[int, float]] = {}
    for i, chunk in enumerate(items):
        cid = chunk.chunk_id or f"_{i}"
        if cid not in out:  # keep the best (first) occurrence
            out[cid] = (i + 1, float(chunk.score))
    return out


def explain_retrieval(result: dict[str, Any]) -> list[dict[str, Any]]:
    """Per-final-chunk provenance: how each stage ranked/scored every returned
    chunk, and a short human-readable "why it surfaced". Pure — powers the UI
    debug panel and makes the ranking auditable instead of a black box."""
    bm = _rank_map(result.get("bm25_results") or [])
    ve = _rank_map(result.get("vector_results") or [])
    fu = _rank_map(result.get("fused_results") or [])

    reranked: Sequence[ScoredChunk] = result.get("reranked_results") or []
    ce_ran = bool(reranked) and reranked[0].score_type == ScoreType.CROSS_ENCODER
    ce = _rank_map(reranked) if ce_ran else {}

    rows: list[dict[str, Any]] = []
    for i, chunk in enumerate(result.get("final_chunks") or []):
        cid = chunk.chunk_id or f"_{i}"
        meta = chunk.metadata
        b, v, f, c = bm.get(cid), ve.get(cid), fu.get(cid), ce.get(cid)
        reasons: list[str] = []
        if b:
            reasons.append(f"BM25 #{b[0]}")
        if v:
            reasons.append(f"vector #{v[0]} (cos {v[1]:.2f})")
        if f:
            reasons.append(f"RRF #{f[0]}")
        if c:
            reasons.append(f"cross-encoder {c[1]:.0%}")
        rows.append(
            {
                "rank": i + 1,
                "chunk_id": cid,
                "file_name": meta.get("file_name", ""),
                "section_id": meta.get("section_id", ""),
                "bm25_rank": b[0] if b else None,
                "vector_rank": v[0] if v else None,
                "vector_similarity": round(v[1], 4) if v else None,
                "rrf_rank": f[0] if f else None,
                "rrf_score": round(f[1], 4) if f else None,
                "cross_encoder_score": round(c[1], 4) if c else None,
                "why": ", ".join(reasons) if reasons else "—",
            }
        )
    return rows
