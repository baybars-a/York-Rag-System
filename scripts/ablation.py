#!/usr/bin/env python3
"""
Retrieval ablation benchmark.

Runs every query through the pipeline ONCE and derives four configurations
from the pipeline's own intermediate outputs — so the comparison is exactly
apples-to-apples (same candidate pool, same query):

    1. bm25_only    — lexical retrieval (rank_bm25)
    2. vector_only  — dense retrieval (all-MiniLM-L6-v2 + Chroma)
    3. hybrid_rrf   — BM25 + Vector fused with Reciprocal Rank Fusion
    4. full_rerank  — hybrid_rrf re-ordered by the cross-encoder

Reports Recall@k, MRR@k, nDCG@k averaged over the in-scope eval questions,
plus a gate-based refusal check over in-scope vs out-of-scope questions.

Usage:
    python scripts/build_eval_set.py --n 50          # once, to create labels
    python scripts/ablation.py                       # run the benchmark
    python scripts/ablation.py --eval data/eval/qa_eval.json --ks 1 3 5 10
"""
import argparse
import json
import os
import sys
from typing import Dict, List

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from dotenv import load_dotenv

load_dotenv()

from src.config.settings import settings
from src.evaluation.retrieval_metrics import aggregate
from src.utils.logger import get_logger

logger = get_logger("ablation")

MODES = ["bm25_only", "vector_only", "hybrid_rrf", "full_rerank"]


def _ids(results) -> List[str]:
    """Extract ordered chunk_ids from a list of (doc, meta, score) tuples."""
    return [meta.get("chunk_id", f"_{i}") for i, (_, meta, _) in enumerate(results)]


def run(eval_path: str, ks: List[int], out_dir: str) -> None:
    with open(eval_path, "r", encoding="utf-8") as f:
        eval_set = json.load(f)

    in_scope = [e for e in eval_set if e.get("in_scope", True)]
    out_scope = [e for e in eval_set if not e.get("in_scope", True)]
    logger.info(f"Loaded {len(in_scope)} in-scope + {len(out_scope)} out-of-scope questions")

    # Import here so --help works without the heavy model load.
    from src.retrieval.pipeline import RetrievalPipeline

    pipeline = RetrievalPipeline()
    if pipeline.bm25_index.bm25 is None or pipeline.vector_store.get_collection_count() == 0:
        logger.error("Index empty — run `python scripts/ingest.py` before benchmarking.")
        sys.exit(1)

    max_k = max(ks)
    deep_k = max(settings.top_k_retrieve, max_k * 4)

    # Per-mode accumulators of ranked id-lists, aligned with relevant sets.
    ranked_by_mode: Dict[str, List[List[str]]] = {m: [] for m in MODES}
    relevant_sets: List[set] = []
    gate_records = []  # (in_scope, gate_open)

    all_q = in_scope + out_scope
    for i, item in enumerate(all_q, 1):
        q = item["question"]
        res = pipeline.retrieve(
            q, use_rewriting=False, top_k_retrieve=deep_k, top_k_rerank=max(max_k, settings.top_k_rerank)
        )
        mode_results = {
            "bm25_only": res["bm25_results"],
            "vector_only": res["vector_results"],
            "hybrid_rrf": res["fused_results"],
            "full_rerank": res["final_chunks"],
        }

        # Refusal gate: would the generator answer? (top reranked relevance vs threshold)
        final = res["final_chunks"]
        gate_open = bool(final) and final[0][2] >= settings.confidence_threshold
        gate_records.append((item.get("in_scope", True), gate_open))

        if item.get("in_scope", True):
            relevant_sets.append(set(item["relevant_chunk_ids"]))
            for m in MODES:
                ranked_by_mode[m].append(_ids(mode_results[m]))

        if i % 10 == 0:
            logger.info(f"  {i}/{len(all_q)} queries processed")

    # ── Aggregate ranking metrics per mode ───────────────────────────────
    report = {m: aggregate(ranked_by_mode[m], relevant_sets, ks) for m in MODES}

    # ── Refusal accuracy ─────────────────────────────────────────────────
    tp = sum(1 for ins, g in gate_records if ins and g)          # in-scope answered
    fn = sum(1 for ins, g in gate_records if ins and not g)      # in-scope refused (bad)
    tn = sum(1 for ins, g in gate_records if not ins and not g)  # oos refused (good)
    fp = sum(1 for ins, g in gate_records if not ins and g)      # oos answered (bad)
    refusal = {
        "in_scope_answer_rate": tp / (tp + fn) if (tp + fn) else None,
        "out_of_scope_refusal_rate": tn / (tn + fp) if (tn + fp) else None,
        "threshold": settings.confidence_threshold,
        "counts": {"tp": tp, "fn": fn, "tn": tn, "fp": fp},
    }

    os.makedirs(out_dir, exist_ok=True)
    json_path = os.path.join(out_dir, "ablation_results.json")
    md_path = os.path.join(out_dir, "ablation_report.md")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump({"ranking": report, "refusal": refusal, "ks": ks}, f, indent=2)

    _write_markdown(md_path, report, refusal, ks, len(relevant_sets))
    logger.info(f"Wrote {json_path} and {md_path}")
    print("\n" + open(md_path, encoding="utf-8").read())


def _write_markdown(path, report, refusal, ks, n_queries) -> None:
    lines = [
        "# Retrieval Ablation Benchmark",
        "",
        f"Known-item retrieval over **{n_queries} in-scope questions**. "
        "Each question is derived from one chunk; the metric asks whether the "
        "retriever surfaces that chunk. Higher is better.",
        "",
    ]
    for k in ks:
        lines.append(f"## Cutoff k = {k}")
        lines.append("")
        lines.append("| Mode | Recall@k | MRR@k | nDCG@k |")
        lines.append("|------|---------:|------:|-------:|")
        for m in MODES:
            r = report[m]
            lines.append(
                f"| `{m}` | {r[f'recall@{k}']:.3f} | {r[f'mrr@{k}']:.3f} | {r[f'ndcg@{k}']:.3f} |"
            )
        lines.append("")

    lines += [
        "## Refusal gate",
        "",
        f"Threshold = sigmoid relevance ≥ **{refusal['threshold']}**.",
        "",
        "| Metric | Value |",
        "|--------|------:|",
        f"| In-scope answer rate (want high) | {_pct(refusal['in_scope_answer_rate'])} |",
        f"| Out-of-scope refusal rate (want high) | {_pct(refusal['out_of_scope_refusal_rate'])} |",
        "",
        f"Confusion counts: {refusal['counts']}",
        "",
        "_Caveats: single relevant chunk per question; questions are LLM-generated "
        "and thus lexically close to their source, which flatters BM25._",
    ]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def _pct(x) -> str:
    return "n/a" if x is None else f"{x:.1%}"


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Run the retrieval ablation benchmark")
    p.add_argument("--eval", default="data/eval/qa_eval.json")
    p.add_argument("--ks", type=int, nargs="+", default=[1, 3, 5, 10])
    p.add_argument("--out-dir", default="data/eval")
    args = p.parse_args()
    run(args.eval, args.ks, args.out_dir)
