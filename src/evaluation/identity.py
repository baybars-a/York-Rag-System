"""Fail closed before scoring or reusing a cache."""

import json
from pathlib import Path
from typing import Any


def checked_rows(path: str) -> list[dict[str, Any]]:
    from src.ingestion.snapshot import current, records

    generation = current()
    by_file: dict[str, set[str]] = {}
    for meta in records(generation)["metadatas"]:
        by_file.setdefault(meta["source_id"], set()).add(meta["chunk_id"])
    rows = json.loads(Path(path).read_text(encoding="utf8"))
    if not rows or len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Evaluation requires distinct item IDs")
    for row in rows:
        files = row.get("source_files", [])
        ids = row["relevant_chunk_ids"]
        expected = {i for f in files for i in by_file.get(f, set())}
        if (
            row.get("snapshot") != generation["snapshot"]
            or row.get("schema") != "document-v2"
            or any(f not in by_file for f in files)
            or len(ids) != len(set(ids))
            or set(ids) != expected
            or bool(expected) != row["in_scope"]
        ):
            raise ValueError(
                f"Incompatible gold labels for {row['id']}. Compile from reviewed source files."
            )
    return rows


def provenance(row: dict) -> str:
    if row.get("provenance"):
        return row["provenance"]
    if row["id"].startswith("gen"):
        return "generated"
    if row["id"].startswith(("oos", "hw")):
        return "manual"
    return "unknown"


def group_rows(rows: list[dict], out_path: str) -> list[dict]:
    """Conservative connected components. Unreviewed matches never constitute a holdout."""
    import re
    from collections import defaultdict
    from itertools import combinations

    def normal(text):
        return " ".join(text.casefold().split())

    def policy(name):
        return re.sub(r"(^\d+_|20\d\d|[^a-z])", "", name.casefold().rsplit(".", 1)[0])

    def related(name):
        # Group broad policy families before splitting. This is intentionally
        # conservative. A versioned holdout still requires independent curation.
        normalized = policy(name)
        keys = {normalized}
        for category, pattern in (
            ("assessment", "academicaccommodation|academicconsideration|conductofexam"),
            ("grades", "gradingscheme|passfail|minimumgrade|grade(reappraisal|point)|progression"),
            ("workplace", "hybridwork|disconnecting|electronicmonitoring"),
            ("conflicts", "conflictofinterest|personalrelationships"),
            ("closure", "classcancellation|weatheremergency"),
            (
                "information",
                "datagovernance|informationsecurity|accesstoinformation|electronicmail",
            ),
            ("procurement", "procurement|selectionofcontractors|reimbursementofexpenses"),
            ("integrity", "whistleblow|fraudtheft"),
        ):
            if re.search(pattern, normalized):
                keys.add(category)
        return keys

    ids = [r["id"] for r in rows]
    groups = list(ids)
    if len(set(ids)) != len(rows):
        raise ValueError("Duplicate evaluation IDs")
    docs = [{g for f in r.get("source_files", []) for g in related(f)} for r in rows]
    terms = [set(re.findall(r"\w+", normal(r["question"]))) for r in rows]
    for i, j in combinations(range(len(rows)), 2):
        if (
            docs[i] & docs[j]
            or (rows[i].get("family") and rows[i]["family"] == rows[j].get("family"))
            or len(terms[i] & terms[j]) >= 0.72 * len(terms[i] | terms[j])
        ):
            a, b = groups[i], groups[j]
            if a != b:
                groups = [min(a, b) if g in (a, b) else g for g in groups]
    labels: dict[str, set[tuple]] = defaultdict(set)
    for r in rows:
        labels[normal(r["question"])].add((r["in_scope"], tuple(sorted(r["source_files"]))))
    good, queue = [], []
    for group, row in zip(groups, rows, strict=True):
        item = {**row, "family": group, "provenance": provenance(row)}
        conflict = len(labels[normal(row["question"])]) > 1
        if conflict or item["provenance"] != "manual":
            queue.append({**item, "reason": "conflict" if conflict else "needs independent review"})
        if not conflict:
            good.append(item)
    path = Path(out_path).with_suffix(".review.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(queue, ensure_ascii=False, indent=2), encoding="utf8")
    return good


def grouped_folds(rows: list[dict], n: int) -> list[list[int]]:
    groups: dict[str, list[int]] = {}
    for i, r in enumerate(rows):
        groups.setdefault(r["family"], []).append(i)
    if not 2 <= n <= len(groups):
        raise ValueError("Insufficient groups for cross-validation")
    folds: list[list[int]] = [[] for _ in range(n)]
    for group in sorted(groups.values(), key=len, reverse=True):
        label = rows[group[0]]["in_scope"]
        dest = min(folds, key=lambda f: (sum(rows[i]["in_scope"] == label for i in f), len(f)))
        dest.extend(group)
    return folds


def fingerprint(rows: list[dict], k: int, split: list[list[int]]) -> str:
    import hashlib
    import importlib.metadata as md

    from src.config.settings import settings
    from src.ingestion.snapshot import current, digest

    base = Path(__file__).resolve().parents[2]
    code = {
        p.relative_to(base).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for d in ("src", "scripts")
        for p in (base / d).rglob("*.py")
    }
    versions = {
        k: md.version(k)
        for k in ("transformers", "sentence-transformers", "torch", "bm25s", "chromadb")
    }
    return digest(
        [
            rows,
            k,
            split,
            code,
            versions,
            current(),
            settings.model_dump(exclude={"api_shared_secret"}),
        ]
    )
