#!/usr/bin/env python3
"""
Failure-mode analysis for the retrieval + refusal pipeline.

Where the ablation benchmark answers "how good are the numbers?", this answers
"*when the system is wrong, why?*" — the more useful question for deciding what
to fix next. Every question is placed in exactly one bucket with a precise,
mechanical definition (no human judgement, fully reproducible).

Ground truth is document-level (see build_handwritten_eval.py): a "hit" means a
chunk from an acceptable source document appears at the given rank. Definitions
below are stated in terms of where the ground-truth chunk sits in each stage.

In-scope buckets (single label, checked in priority order):
  success          — a relevant chunk is in the final top-k AND the refusal gate
                     is open (the system would answer, correctly).
  false_refusal    — a relevant chunk IS in the final top-k, but the gate closed
                     (top relevance < threshold): retrieval was right, the gate
                     was wrong. Symptom of a mis-calibrated threshold.
  rerank_demotion  — a relevant chunk was in the fused candidate pool but did not
                     survive into the final top-k: the cross-encoder ranked it out.
  retrieval_miss   — no relevant chunk was retrieved by BM25 *or* vector search
                     within top_k_retrieve: the candidate pool never contained the
                     answer, so nothing downstream could recover it.

Out-of-scope buckets:
  correct_refusal  — gate closed on an out-of-scope question (desired).
  false_answer     — gate open on an out-of-scope question (would hallucinate).

Each miss/demotion also records which retriever(s) *did* surface the answer
(bm25 / vector / neither), which quantifies how often hybrid retrieval rescues a
query one retriever alone would have missed.

Usage:
    python -m scripts.build_handwritten_eval            # build labels first
    python -m scripts.error_analysis                    # analyse at k=5
    python -m scripts.error_analysis --k 5 --eval data/eval/qa_handwritten.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter

from dotenv import load_dotenv

from src.config.settings import settings
from src.evaluation.stats_utils import wilson_ci
from src.llm.generator import gate_decision
from src.utils.logger import get_logger

load_dotenv()

logger = get_logger("error_analysis")


def _ids(results) -> list[str]:
    return [c.chunk_id or f"_{i}" for i, c in enumerate(results)]


def _hit(ids: list[str], relevant: set[str], k: int | None = None) -> bool:
    pool = ids if k is None else ids[:k]
    return any(cid in relevant for cid in pool)


def run(eval_path: str, k: int, out_dir: str) -> None:
    with open(eval_path, encoding="utf-8") as f:
        eval_set = json.load(f)

    from src.retrieval.pipeline import RetrievalPipeline

    pipeline = RetrievalPipeline()
    if not pipeline.bm25_index.is_ready or pipeline.vector_store.get_collection_count() == 0:
        logger.error("Index empty — run `python -m scripts.ingest` before analysing.")
        sys.exit(1)

    deep_k = max(settings.top_k_retrieve, k * 4)
    threshold = settings.confidence_threshold

    in_buckets: Counter = Counter()
    oos_buckets: Counter = Counter()
    rescue: Counter = Counter()          # which retriever caught a demoted/missed answer
    records: list[dict] = []             # per-question detail for the report

    n_in = sum(1 for e in eval_set if e.get("in_scope", True))
    n_oos = len(eval_set) - n_in
    logger.info(f"Analysing {n_in} in-scope + {n_oos} out-of-scope questions at k={k}")

    for i, item in enumerate(eval_set, 1):
        res = pipeline.retrieve(
            item["question"],
            use_rewriting=False,
            top_k_retrieve=deep_k,
            top_k_rerank=max(k, settings.top_k_rerank),
        )
        final = res["final_chunks"]
        # Same score-type-aware gate the production path uses.
        refused, top_score = gate_decision(final)
        gate_open = not refused

        if not item.get("in_scope", True):
            bucket = "correct_refusal" if not gate_open else "false_answer"
            oos_buckets[bucket] += 1
            records.append({"id": item.get("id", ""), "scope": "oos", "bucket": bucket})
            continue

        relevant = set(item["relevant_chunk_ids"])
        in_bm25 = _hit(_ids(res["bm25_results"]), relevant)
        in_vector = _hit(_ids(res["vector_results"]), relevant)
        in_fused = _hit(_ids(res["fused_results"]), relevant)
        in_final = _hit(_ids(final), relevant, k)

        if in_final and gate_open:
            bucket = "success"
        elif in_final and not gate_open:
            bucket = "false_refusal"
        elif in_fused:
            bucket = "rerank_demotion"
        else:
            bucket = "retrieval_miss"

        in_buckets[bucket] += 1

        # For non-success cases, note which retriever(s) would have caught it.
        if bucket != "success":
            if in_bm25 and in_vector:
                rescue["both_retrievers_had_it"] += 1
            elif in_bm25:
                rescue["bm25_only_had_it"] += 1
            elif in_vector:
                rescue["vector_only_had_it"] += 1
            else:
                rescue["neither_retriever_had_it"] += 1

        records.append(
            {
                "id": item.get("id", ""),
                "scope": "in",
                "bucket": bucket,
                "top_relevance": round(top_score, 3) if final else None,
                "in_bm25": in_bm25,
                "in_vector": in_vector,
            }
        )
        if i % 10 == 0:
            logger.info(f"  {i}/{len(eval_set)} processed")

    _write_report(out_dir, k, threshold, n_in, n_oos, in_buckets, oos_buckets, rescue, records)


def _pct(n: int, total: int) -> str:
    return "0%" if total == 0 else f"{n / total:.0%}"


def _pct_ci(n: int, total: int) -> str:
    """Rate with its Wilson 95% interval — mandatory at these sample sizes."""
    if total == 0:
        return "n/a"
    lo, hi = wilson_ci(n, total)
    return f"[{lo:.0%}, {hi:.0%}]"


def _write_report(out_dir, k, threshold, n_in, n_oos, in_b, oos_b, rescue, records) -> None:
    os.makedirs(out_dir, exist_ok=True)
    json_path = os.path.join(out_dir, "error_analysis.json")
    md_path = os.path.join(out_dir, "error_analysis.md")

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "k": k,
                "threshold": threshold,
                "n_in_scope": n_in,
                "n_out_of_scope": n_oos,
                "in_scope_buckets": dict(in_b),
                "out_of_scope_buckets": dict(oos_b),
                "rescue": dict(rescue),
                "records": records,
            },
            f,
            indent=2,
        )

    order = ["success", "false_refusal", "rerank_demotion", "retrieval_miss"]
    labels = {
        "success": "Correct — relevant chunk in top-k and gate open",
        "false_refusal": "False refusal — retrieved, but gate wrongly closed",
        "rerank_demotion": "Reranker demotion — in candidate pool, ranked out of top-k",
        "retrieval_miss": "Retrieval miss — neither BM25 nor vector surfaced it",
    }
    n_fail = n_in - in_b.get("success", 0)

    lines = [
        "# Failure-Mode Analysis",
        "",
        f"Hand-written eval set: **{n_in} in-scope** + **{n_oos} out-of-scope** "
        f"questions, evaluated at **k = {k}** with refusal threshold "
        f"**{threshold}**. Questions are paraphrased so they do not share "
        "vocabulary with their source policy; ground truth is document-level.",
        "",
        "## In-scope outcomes",
        "",
        "| Outcome | Count | % of in-scope | 95% CI |",
        "|---------|------:|--------------:|:------:|",
    ]
    for b in order:
        c = in_b.get(b, 0)
        lines.append(f"| {labels[b]} | {c} | {_pct(c, n_in)} | {_pct_ci(c, n_in)} |")
    lines += [
        "",
        f"**Overall success rate: {_pct(in_b.get('success', 0), n_in)}** "
        f"({in_b.get('success', 0)}/{n_in}, 95% CI {_pct_ci(in_b.get('success', 0), n_in)}).",
        "",
    ]

    if n_fail:
        lines += [
            "## Failure breakdown (share of the errors)",
            "",
            "| Failure mode | Count | % of failures |",
            "|--------------|------:|--------------:|",
        ]
        for b in ["retrieval_miss", "rerank_demotion", "false_refusal"]:
            c = in_b.get(b, 0)
            lines.append(f"| {labels[b].split(' — ')[0]} | {c} | {_pct(c, n_fail)} |")
        lines.append("")

    lines += [
        "## Where the answer was, when we got it wrong",
        "",
        "For every non-success in-scope question, which retriever's candidate list "
        "actually contained a relevant chunk. This quantifies how often hybrid "
        "retrieval matters.",
        "",
        "| Situation | Count |",
        "|-----------|------:|",
    ]
    for key in [
        "both_retrievers_had_it",
        "bm25_only_had_it",
        "vector_only_had_it",
        "neither_retriever_had_it",
    ]:
        lines.append(f"| {key.replace('_', ' ')} | {rescue.get(key, 0)} |")

    lines += [
        "",
        "## Refusal gate (out-of-scope)",
        "",
        f"n = {n_oos}. At this sample size the intervals below span most of the "
        "range — read them as \"we do not yet know\", not as a measured rate.",
        "",
        "| Outcome | Count | % of out-of-scope | 95% CI |",
        "|---------|------:|------------------:|:------:|",
        f"| Correct refusal | {oos_b.get('correct_refusal', 0)} | "
        f"{_pct(oos_b.get('correct_refusal', 0), n_oos)} | "
        f"{_pct_ci(oos_b.get('correct_refusal', 0), n_oos)} |",
        f"| False answer (would hallucinate) | {oos_b.get('false_answer', 0)} | "
        f"{_pct(oos_b.get('false_answer', 0), n_oos)} | "
        f"{_pct_ci(oos_b.get('false_answer', 0), n_oos)} |",
        "",
        "## Per-question detail",
        "",
        "| id | scope | outcome | top relevance | in bm25 | in vector |",
        "|----|-------|---------|--------------:|:-------:|:---------:|",
    ]
    for r in records:
        lines.append(
            f"| {r['id']} | {r['scope']} | {r['bucket']} | "
            f"{r.get('top_relevance', '')} | "
            f"{'yes' if r.get('in_bm25') else ''} | {'yes' if r.get('in_vector') else ''} |"
        )

    lines += [
        "",
        "---",
        "_Buckets are mechanically defined (see `scripts/error_analysis.py` docstring); "
        "no human judgement enters the classification. Generation-level failures "
        "(hallucination despite correct retrieval, citation accuracy) are a separate "
        "layer and are not measured here._",
    ]

    with open(md_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    logger.info(f"Wrote {json_path} and {md_path}")
    print("\n" + "\n".join(lines))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Retrieval/refusal failure-mode analysis")
    p.add_argument("--eval", default="data/eval/qa_handwritten.json")
    p.add_argument("--k", type=int, default=5)
    p.add_argument("--out-dir", default="data/eval")
    args = p.parse_args()
    run(args.eval, args.k, args.out_dir)
