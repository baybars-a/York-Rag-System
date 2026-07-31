#!/usr/bin/env python3
"""
Characterise an eval set before trusting conclusions drawn from it.

The specific worry this exists to answer: LLM-generated questions are written
*from* the source document, so they tend to reuse its vocabulary. A set with that
bias systematically flatters lexical retrieval — which would quietly corrupt the
one comparison the larger eval set was built to settle (does BM25 earn its
place?). Measuring the bias is the difference between a benchmark and a
self-fulfilling prophecy.

Reports, per source file of questions:
  * n, and how many distinct documents are covered
  * lexical overlap between each question and its source document — the fraction
    of the question's content words that also appear in the source
  * question length, and duplicate detection

Usage:
    python -m scripts.eval_set_stats
    python -m scripts.eval_set_stats --sets data/eval/handwritten_questions.jsonl \
        data/eval/generated_questions.jsonl
"""
from __future__ import annotations

import argparse
import json
import os
from statistics import mean, median

from dotenv import load_dotenv

from scripts.generate_eval_set_v2 import lexical_overlap
from src.config.settings import settings
from src.evaluation.stats_utils import bootstrap_ci
from src.ingestion.document_loader import load_documents
from src.utils.logger import get_logger

load_dotenv()

logger = get_logger("eval_set_stats")


def _load_jsonl(path: str) -> list[dict]:
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#"):
                rows.append(json.loads(line))
    return rows


def _source_text_by_file() -> dict[str, str]:
    by_file: dict[str, str] = {}
    for d in load_documents(settings.docs_path):
        name = d.metadata.get("file_name", "")
        by_file[name] = by_file.get(name, "") + "\n" + d.page_content
    return by_file


def describe(path: str, sources: dict[str, str]) -> dict:
    rows = [r for r in _load_jsonl(path) if r.get("in_scope", True)]
    overlaps, lengths, docs = [], [], set()
    for r in rows:
        files = r.get("source_files") or []
        docs.update(files)
        lengths.append(len(r["question"]))
        text = "".join(sources.get(f, "") for f in files)
        if text:
            overlaps.append(lexical_overlap(r["question"], text))

    questions = [r["question"].strip().lower() for r in rows]
    lo, hi = bootstrap_ci(overlaps) if overlaps else (0.0, 0.0)
    return {
        "path": os.path.basename(path),
        "n": len(rows),
        "documents_covered": len(docs),
        "questions_per_document": round(len(rows) / len(docs), 2) if docs else 0,
        "duplicates": len(questions) - len(set(questions)),
        "mean_overlap": round(mean(overlaps), 3) if overlaps else None,
        "median_overlap": round(median(overlaps), 3) if overlaps else None,
        "overlap_ci": [round(lo, 3), round(hi, 3)],
        "mean_question_chars": round(mean(lengths)) if lengths else 0,
    }


def main(paths: list[str], out_dir: str) -> None:
    sources = _source_text_by_file()
    stats = [describe(p, sources) for p in paths if os.path.exists(p)]
    if not stats:
        logger.error("No eval sets found.")
        return

    lines = [
        "# Eval Set Characteristics",
        "",
        "Lexical overlap is the fraction of a question's content words that also "
        "appear in its source document. **High overlap means the question leaks "
        "the document's vocabulary**, which flatters BM25 and makes any "
        "lexical-vs-dense comparison drawn from that set untrustworthy.",
        "",
        "| Set | n | Docs | Q/doc | Dup | Mean overlap | 95% CI | Median | Mean chars |",
        "|---|--:|--:|--:|--:|--:|:--:|--:|--:|",
    ]
    for s in stats:
        lo, hi = s["overlap_ci"]
        lines.append(
            f"| `{s['path']}` | {s['n']} | {s['documents_covered']} | "
            f"{s['questions_per_document']} | {s['duplicates']} | "
            f"{s['mean_overlap']} | [{lo}, {hi}] | {s['median_overlap']} | "
            f"{s['mean_question_chars']} |"
        )

    if len(stats) >= 2:
        hand = next((s for s in stats if "handwritten" in s["path"]), None)
        gen = next((s for s in stats if "generated" in s["path"]), None)
        if hand and gen and hand["mean_overlap"] and gen["mean_overlap"]:
            delta = gen["mean_overlap"] - hand["mean_overlap"]
            hand_lo, hand_hi = hand["overlap_ci"]
            gen_lo, gen_hi = gen["overlap_ci"]
            disjoint = gen_lo > hand_hi or hand_lo > gen_hi
            lines += [
                "",
                f"**Generated vs hand-written overlap: {delta:+.3f}.** "
                + (
                    "The intervals are disjoint, so the generated questions do "
                    "reuse source vocabulary more than the hand-written ones. "
                    "Lexical-vs-dense conclusions should be checked against the "
                    "hand-written subset before being believed."
                    if disjoint
                    else "The intervals overlap, so the generated set is not "
                    "measurably more lexically biased than the hand-written one — "
                    "the paraphrase instruction and the overlap filter in "
                    "`generate_eval_set_v2.py` did their job, and BM25-vs-dense "
                    "conclusions drawn from it are not obviously contaminated."
                ),
            ]

    md = "\n".join(lines)
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "eval_set_stats.md"), "w", encoding="utf-8") as f:
        f.write(md)
    with open(os.path.join(out_dir, "eval_set_stats.json"), "w", encoding="utf-8") as f:
        json.dump(stats, f, indent=2)
    print("\n" + md)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Characterise the eval sets")
    p.add_argument(
        "--sets",
        nargs="+",
        default=[
            "data/eval/handwritten_questions.jsonl",
            "data/eval/generated_questions.jsonl",
        ],
    )
    p.add_argument("--out-dir", default="data/eval")
    args = p.parse_args()
    main(args.sets, args.out_dir)
