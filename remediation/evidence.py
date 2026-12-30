"""Summarize isolated runs without copying questions, credentials, text or private URLs."""

import csv
import json
import statistics as stats
from collections import Counter
from pathlib import Path

from src.evaluation.identity import checked_rows
from src.ingestion import snapshot
from src.ingestion.document_loader import load_documents

dest = Path("runs/v2/evidence")
dest.mkdir(parents=True, exist_ok=True)
runs = Path("runs/v2")
manifest = snapshot.current()
labels = {r["id"]: r for r in checked_rows(str(runs / "manual.json"))}
rank = json.loads((runs / "paired.json").read_text())
if rank["snapshot"] != manifest["snapshot"]:
    raise AssertionError("Ranking snapshot mismatch")
anchors = {m["chunk_id"]: m for m in snapshot.records(manifest)["metadatas"]}
pages = {
    (doc.metadata["file_name"], doc.metadata.get("page_number", "N/A")): doc.page_content
    for doc in load_documents("data/documents")
}


def save(name, rows):
    with (dest / name).open("w", newline="", encoding="utf8") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def inspect(path, manual):
    summary = []
    for line in Path(path).read_text(encoding="utf8").splitlines():
        row = json.loads(line)
        key = str(row["i"])
        event, out = row["last"]
        if not (event == "done" and out["answer"] == row["answer"]):
            raise AssertionError("Terminal text mismatch")
        if out["sources"] != row["sources"]["sources"]:
            raise AssertionError("Terminal evidence mismatch")
        if (out["status"] == "answer") != bool(out["sources"]):
            raise AssertionError("Missing or stale sources")
        if (out["status"] == "refused") != out["refused"]:
            raise AssertionError("Inconsistent refusal flag")
        if manual:
            if labels[key]["question"] != row["q"]:
                raise AssertionError("Question mismatch")
        for source in out["sources"]:
            meta = anchors[source["chunk_id"]]
            if not (meta["snapshot"] == manifest["snapshot"] == source["snapshot"]):
                raise AssertionError("Stale source")
            if meta["file_name"] != source["file_name"]:
                raise AssertionError("Wrong file")
            page = meta.get("page_number", "N/A")
            if page != source["page_number"]:
                raise AssertionError("Wrong page")
            if source.get("url") != meta.get("url"):
                raise AssertionError("URL mismatch")
            if not (source["start"] <= meta["start"] < meta["end"] <= source["end"]):
                raise AssertionError("Anchor outside excerpt")
            original = pages[source["file_name"], page]
            if original[source["start"] : source["end"]] != source["text_preview"]:
                raise AssertionError("Source text mismatch")
        if out["sources"]:
            if out["answer"] != "\n\n".join(
                f"[{i}] {s['text_preview']}" for i, s in enumerate(out["sources"], 1)
            ):
                raise AssertionError("Displayed answer differs from evidence")
        files = {s["file_name"] for s in out["sources"]}
        gold = set(labels[key]["source_files"]) if manual else set()
        summary.append(
            dict(
                id=key,
                family=labels[key]["family"] if manual else "",
                positive=labels[key]["in_scope"] if manual else "",
                status=out["status"],
                reason=out["reason"],
                seconds=row["elapsed"],
                buffered_seconds=round(sum(row["generation"]), 3),
                spans=len(out["sources"]),
                linked=sum(bool(s.get("url")) for s in out["sources"]),
                acceptable_file_present=bool(gold & files) if manual and files else "",
                selected_files=" ".join(sorted(files)),
            )
        )
    print(
        path,
        Counter((r["positive"], r["status"]) for r in summary),
        "spans",
        sum(x["spans"] for x in summary),
        "links",
        sum(x["linked"] for x in summary),
        "file matches",
        sum(x["acceptable_file_present"] is True for x in summary),
        "first",
        summary[0]["seconds"],
        "warm selection",
        stats.median(x["buffered_seconds"] for x in summary[1:] if x["buffered_seconds"]),
    )
    return summary


latest = inspect("final/manual.jsonl", True)
diagnostics = inspect("replay/answers.jsonl", False)
if not (len(latest) == len(labels) == 76 and len(diagnostics) == 18):
    raise AssertionError("Unexpected case count")
if {row["id"] for row in latest} != set(labels) or {row["id"] for row in diagnostics} != {
    str(i) for i in range(1, 19)
}:
    raise AssertionError("Missing or duplicate case ID")
for name, field in [("audit-run", "initial_status"), ("replay", "intermediate_status")]:
    path = Path(name) / "manual.jsonl"
    if path.exists():
        for old, new in zip(inspect(path, True), latest, strict=True):
            if old["id"] != new["id"]:
                raise AssertionError("Misaligned historical row")
            new[field] = old["status"]
families = []
for group in sorted({r["family"] for r in latest}):
    selected = [r for r in latest if r["family"] == group]
    ids = {r["id"] for r in selected}
    paired = [r for r in rank["20"]["rows"] if r["id"] in ids]
    families.append(
        dict(
            group=group,
            n=len(selected),
            positive=sum(x["positive"] for x in selected),
            ce_hits=sum(bool(x["ce"]) for x in paired),
            gate_open=sum(x["ce_open"] for x in paired),
            extracts=sum(x["status"] == "answer" for x in selected),
            accepted_file=sum(x["acceptable_file_present"] is True for x in selected),
            clarify=sum(x["status"] == "clarify" for x in selected),
            refused=sum(x["status"] == "refused" for x in selected),
        )
    )
save("families.csv", families)
save("manual.csv", latest)
save("diagnostics.csv", diagnostics)
save("ranking.csv", [dict(depth=d, **row) for d in (20, 40) for row in rank[str(d)]["rows"]])
for d in ("20", "40"):
    rank[d].pop("rows")
(dest / "paired.json").write_text(json.dumps(rank, indent=2) + "\n", encoding="utf8")
queue = json.loads((runs / "combined.review.json").read_text(encoding="utf8"))
save(
    "review.csv",
    [
        dict(
            id=r["id"],
            group=r["family"],
            reason=r["reason"],
            alternatives="",
            verified_passage="",
            required_clauses="",
            current_version="",
            reviewer="",
        )
        for r in queue
    ],
)
print("quarantined", [r["id"] for r in queue if r["reason"] == "conflict"])
