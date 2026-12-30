"""Partition audit only. No item in these pools is eligible as unseen evidence."""

import json
from collections import defaultdict
from pathlib import Path

from policy_review.history import read, require, unique
from policy_review.store import load


def conflicts(generated, queue):
    grouped = defaultdict(list)
    require(generated.keys() == queue.keys(), "Review pool is incomplete")
    for key, item in generated.items():
        grouped[" ".join(item["question"].casefold().split())].append(key)
    pairs = [
        sorted(ids)
        for ids in grouped.values()
        if len({tuple(sorted(generated[i]["source_files"])) for i in ids}) > 1
    ]
    require(
        {k for ids in pairs for k in ids}
        == {k for k, v in queue.items() if v["reason"] == "conflict"},
        "Conflicts changed",
    )
    return sorted(pairs)


def check_partitions(items):
    """The same scenario, paraphrase, family or document cannot straddle partitions."""
    seen = {}
    for r in items:
        keys = [("family", r["family"]), ("question", " ".join(r["question"].casefold().split()))]
        keys.extend(("scenario", s) for s in r["scenarios"])
        keys.extend(("document", s) for s in r.get("source_files", []))
        for key in keys:
            require(seen.setdefault(key, r["split"]) == r["split"], "Related cases cross splits")


def audit(folder):
    def source(path):
        return unique(
            [json.loads(line) for line in Path(path).read_text(encoding="utf8").splitlines()],
            lambda r: r["id"],
        )

    ledger, labels = load(folder)
    manual = source("data/eval/handwritten_questions.jsonl")
    gen = source("data/eval/generated_questions.jsonl")
    queue = unique(read(Path("remediation/review.csv")), lambda r: r["id"])
    require(len(gen) == 172 and not (gen.keys() & manual.keys()), "Overlapping pools")
    require(manual.keys() == labels.keys(), "Missing original manual row")
    for k, r in manual.items():
        require(
            all(r.get(f, []) == labels[k][f] for f in ("question", "in_scope", "source_files")),
            "Original manual label or question changed",
        )
    disputes = conflicts(gen, queue)
    require(
        len(disputes) == 2 and all(len(pair) == 2 for pair in disputes), "Joint review required"
    )

    # Coarse pre-split scenario links. These are additional exclusion groups, never features.
    related = [
        ["hw01", "hw02", "hw03", "hw08", "oos36", "oos37", "oos31"],
        ["hw04", "hw14", "hw15", "hw16", "hw17", "hw28", "oos32", "oos35", "oos17"],
        ["hw07", "hw29", "oos01"],
        ["hw09", "hw10", "hw12", "hw18", "hw34", "oos09"],
        ["hw11", "hw20", "hw21", "hw36", "oos25", "oos31"],
        ["hw26", "oos39"],
        ["hw27", "oos40"],
        ["hw32", "oos11"],
        ["hw05", "oos07", "oos38"],
        ["hw22", "hw23", "hw30", "hw35", "oos29"],
        ["hw24", "oos22"],
        ["hw25", "hw33", "oos36"],
    ]
    items = []
    for key, r in ledger.cases.items():
        parent = r.get("parent", key)
        label = labels[parent]
        require(r["family"] == label["family"], "Paraphrase detached from its parent")
        scenarios = [str(i) for i, ids in enumerate(related) if parent in ids]
        items.append(
            dict(
                id=key,
                family=r["family"],
                scenarios=scenarios,
                source_files=label["source_files"],
                question=r["question"],
                split="development",
            )
        )
    check_partitions(items)
    for item in items:
        del item["question"], item["source_files"]
    with (folder / "partitions.json").open("x", encoding="utf8") as f:
        json.dump(
            dict(
                development=items,
                generated_joint_review=disputes,
                generated_votes=0,
                historical_mixed_votes=0,
                holdout=[],
            ),
            f,
            indent=2,
        )
    ledger.close()
    print(
        "Development",
        len(items),
        "generated review only",
        len(gen),
        "joint disputes",
        len(disputes),
        "holdout",
        0,
    )


if __name__ == "__main__":
    import sys

    audit(Path(sys.argv[1]))
