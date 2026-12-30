"""Compile source-document labels against the active verified index.

The hand-authored and generated question files contain source identities.
Expand each acceptable source to every chunk it owns. A hit tests document
retrieval only. Generated candidates still require independent review.
Use --src and --out to create a separate run for each dataset.
"""

import argparse
import json
import os
import sys
from collections import defaultdict

from dotenv import load_dotenv

from src.utils.logger import get_logger

load_dotenv()

logger = get_logger("build_handwritten_eval")


def _load_source(src_path: str) -> list[dict]:
    items = []
    with open(src_path, encoding="utf-8") as f:
        for lineno, line in enumerate(f, 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            try:
                items.append(json.loads(line))
            except json.JSONDecodeError as exc:
                logger.error(f"{src_path}:{lineno}: invalid JSON — {exc}")
                sys.exit(1)
    return items


def main(src_path: str, out_path: str) -> None:
    source = _load_source(src_path)
    from src.evaluation.identity import group_rows
    from src.ingestion.snapshot import current, records

    manifest = current()
    file_to_chunks: dict[str, list[str]] = defaultdict(list)
    for meta in records(manifest)["metadatas"]:
        file_to_chunks[meta["source_id"]].append(meta["chunk_id"])
    source = group_rows(source, out_path)

    known_files: set[str] = set(file_to_chunks)

    eval_set = []
    missing: list[str] = []
    empty: list[str] = []

    for item in source:
        in_scope = bool(item.get("in_scope", True))
        files = item.get("source_files", []) or []

        if in_scope and not files:
            logger.error(f"{item.get('id')}: in-scope question has no source_files.")
            sys.exit(1)

        relevant: list[str] = []
        for fn in files:
            if fn not in known_files:
                missing.append(f"{item.get('id')} -> {fn}")
                continue
            if not file_to_chunks[fn]:
                empty.append(f"{item.get('id')} -> {fn}")
            relevant.extend(file_to_chunks[fn])

        eval_set.append(
            {
                "question": item["question"],
                "snapshot": manifest["snapshot"],
                "schema": "document-v2",
                "source_files": files,
                "family": item["family"],
                "provenance": item["provenance"],
                "review": item.get("review", "unadjudicated"),
                **{k: item[k] for k in ("quote", "start", "end", "coordinate_space") if k in item},
                "relevant_chunk_ids": relevant,
                "source_file": ", ".join(files),
                "in_scope": in_scope,
                "id": item.get("id", ""),
            }
        )

    if missing:
        logger.error(
            "Referenced source files not present in the corpus (fix the filename "
            "in the .jsonl, or add the document):\n  " + "\n  ".join(missing)
        )
        sys.exit(1)
    if empty:
        logger.warning("Source files that produced zero chunks:\n  " + "\n  ".join(empty))

    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(eval_set, f, indent=2, ensure_ascii=False)

    in_scope_n = sum(1 for e in eval_set if e["in_scope"])
    avg_labels = (
        sum(len(e["relevant_chunk_ids"]) for e in eval_set if e["in_scope"]) / in_scope_n
        if in_scope_n
        else 0
    )
    logger.info(
        f"Wrote {len(eval_set)} items ({in_scope_n} in-scope, "
        f"{len(eval_set) - in_scope_n} out-of-scope) -> {out_path}"
    )
    logger.info(f"Avg relevant chunks per in-scope question: {avg_labels:.1f}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Compile hand-written eval labels")
    p.add_argument("--src", default="data/eval/handwritten_questions.jsonl")
    p.add_argument("--out", default="runs/v2/manual.json")
    args = p.parse_args()
    main(args.src, args.out)
