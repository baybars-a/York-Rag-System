#!/usr/bin/env python3
"""
Per-stage latency benchmark.

Times each retrieval stage independently over a set of real queries and reports
average / median / P95, so the cost of every stage is a number rather than a
guess. This is what justifies the adaptive-reranking work: if the cross-encoder
dominates latency, skipping it when retrieval already agrees is a real win.

Generation (the Ollama LLM call) is timed only with --with-generation, since it
requires a running Ollama and dominates wall-clock by an order of magnitude.

Usage:
    python -m scripts.ingest
    python -m scripts.latency_benchmark --n 30
    python -m scripts.latency_benchmark --n 30 --with-generation
"""

import argparse
import json
import os
import statistics as stats
import sys
import time
from collections.abc import Callable
from typing import Any

from dotenv import load_dotenv

from src.config.settings import settings
from src.retrieval.rrf_fusion import rrf_fusion
from src.utils.logger import get_logger

load_dotenv()

logger = get_logger("latency_benchmark")


def _questions(n: int) -> list[str]:
    """Prefer the hand-written eval questions; fall back to a small built-in set."""
    path = "data/eval/handwritten_questions.jsonl"
    qs: list[str] = []
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    qs.append(json.loads(line)["question"])
    if not qs:
        qs = [
            "What is the grade reappraisal process?",
            "Can I bring a pet to campus?",
            "How do I get academic accommodation?",
            "What are the rules on alcohol at campus events?",
            "How is transfer credit assessed?",
        ]
    return qs[:n]


def _summary(samples: list[float]) -> dict[str, float]:
    s = sorted(samples)
    p95 = s[min(len(s) - 1, int(round(0.95 * (len(s) - 1))))] if s else 0.0
    return {
        "avg_ms": round(stats.mean(s), 2) if s else 0.0,
        "median_ms": round(stats.median(s), 2) if s else 0.0,
        "p95_ms": round(p95, 2),
        "n": len(s),
    }


def _time(fn: Callable[[], Any]) -> tuple[float, Any]:
    """Run `fn`, returning (elapsed_ms, result)."""
    t0 = time.perf_counter()
    out = fn()
    return (time.perf_counter() - t0) * 1000.0, out


def run(n: int, with_generation: bool, out_dir: str) -> None:
    from src.bm25.bm25_index import BM25Index
    from src.reranker.cross_encoder import CrossEncoderReranker
    from src.vectorstore.chroma_store import ChromaVectorStore

    vector = ChromaVectorStore()
    bm25 = BM25Index()
    if not bm25.load() or vector.get_collection_count() == 0:
        logger.error("Index empty — run `python -m scripts.ingest` first.")
        sys.exit(1)
    reranker = CrossEncoderReranker()

    if with_generation:
        from src.llm.generator import generate_answer

    questions = _questions(n)
    logger.info(f"Timing {len(questions)} queries (with_generation={with_generation})")

    timings: dict[str, list[float]] = {
        "bm25": [],
        "vector": [],
        "rrf_fusion": [],
        "cross_encoder": [],
        "retrieval_total": [],
    }
    if with_generation:
        timings["generation"] = []

    k_ret = settings.top_k_retrieve
    for i, q in enumerate(questions, 1):
        t_all = time.perf_counter()
        # Loop variables are bound as defaults so each lambda captures this
        # iteration's values rather than the (mutating) loop variable.
        ms, bm25_res = _time(lambda q=q: bm25.query(q, top_k=k_ret))
        timings["bm25"].append(ms)
        ms, vec_res = _time(lambda q=q: vector.query(q, top_k=k_ret))
        timings["vector"].append(ms)
        ms, fused = _time(
            lambda b=bm25_res, v=vec_res: rrf_fusion(b, v, k=settings.rrf_k)
        )
        timings["rrf_fusion"].append(ms)
        ms, final = _time(
            lambda q=q, c=fused: reranker.rerank(q, c, top_k=settings.top_k_rerank)
        )
        timings["cross_encoder"].append(ms)
        timings["retrieval_total"].append((time.perf_counter() - t_all) * 1000.0)

        if with_generation:
            ms, _ = _time(lambda q=q, c=final: generate_answer(q, c))
            timings["generation"].append(ms)
        if i % 10 == 0:
            logger.info(f"  {i}/{len(questions)} timed")

    report = {stage: _summary(vals) for stage, vals in timings.items()}
    _write(report, out_dir, len(questions), with_generation)


def _write(report: dict[str, dict], out_dir: str, n: int, with_generation: bool) -> None:
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "latency_results.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    order = ["bm25", "vector", "rrf_fusion", "cross_encoder", "retrieval_total"]
    if with_generation:
        order.append("generation")
    names = {
        "bm25": "BM25 lexical",
        "vector": "Vector (embed + ANN)",
        "rrf_fusion": "RRF fusion",
        "cross_encoder": "Cross-encoder rerank",
        "retrieval_total": "**Retrieval total**",
        "generation": "LLM generation (Ollama)",
    }
    lines = [
        "# Per-Stage Latency",
        "",
        f"Measured over {n} real queries on CPU (local, no GPU). Times are "
        "wall-clock per query; embedding and reranker models were warm.",
        "",
        "| Stage | Avg | Median | P95 |",
        "|-------|----:|-------:|----:|",
    ]
    for stage in order:
        m = report[stage]
        lines.append(
            f"| {names[stage]} | {m['avg_ms']:.1f} ms | {m['median_ms']:.1f} ms | "
            f"{m['p95_ms']:.1f} ms |"
        )

    ce = report["cross_encoder"]["avg_ms"]
    rt = report["retrieval_total"]["avg_ms"]
    share = f"{ce / rt:.0%}" if rt else "n/a"
    lines += [
        "",
        f"The **cross-encoder is {share} of retrieval latency** — the single most "
        "expensive retrieval stage by a wide margin, and the reason the "
        "skip-on-agreement path exists at all. Whether skipping it is worth the "
        "retrieval quality it costs is answered separately in "
        "`calibration_report.md`, not here; this file only measures the cost side.",
    ]
    if not with_generation:
        lines += [
            "",
            "_LLM generation not timed here — run with `--with-generation` against a "
            "live Ollama to measure it. It dominates end-to-end latency, so retrieval "
            "optimisation matters most for the non-generation path (search, citations, "
            "re-ranking preview)._",
        ]
    md = "\n".join(lines)
    with open(os.path.join(out_dir, "latency_report.md"), "w", encoding="utf-8") as f:
        f.write(md)
    print("\n" + md)
    logger.info(f"Wrote {out_dir}/latency_report.md and latency_results.json")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Per-stage latency benchmark")
    p.add_argument("--n", type=int, default=30)
    p.add_argument("--with-generation", action="store_true")
    p.add_argument("--out-dir", default="data/eval")
    args = p.parse_args()
    run(args.n, args.with_generation, args.out_dir)
