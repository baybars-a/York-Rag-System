"""Local operator-only diagnostics. Keep case links and family IDs in private storage."""

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

from policy_review.history import require
from policy_review.report import summary
from policy_review.store import load, read


def analyze(folder):
    ledger, labels = load(folder)
    history = read(folder / "history.json")["cases"]
    anchors = read(folder / "anchors.json")
    families = defaultdict(Counter)
    rows = []
    for key, row in ledger.cases.items():
        r = row["trace"]
        b = row["baseline"]
        c = row["candidate"]
        manual = row["pool"] == "manual"
        if manual:
            require(
                ledger.cases[key]["family"] == history[key]["before"]["family"], "Different family"
            )
        ranks = {}
        for stage, hits in r.items():
            ranks[stage] = next(
                (
                    n
                    for n, h in enumerate(hits, 1)
                    if manual and h["id"] in labels[key]["relevant_chunk_ids"]
                ),
                None,
            )
        handles = {
            f"P{i}": anchors[h["id"]]["source_id"] for i, h in enumerate(r["final_chunks"], 1)
        }
        selection = None
        if row["raw"] is not None:
            try:
                selection = json.loads(row["raw"])
            except ValueError:
                selection = "Malformed selection"
        transition = b["status"] + " -> " + c["status"]
        families[(row["pool"], row["family"])][transition] += 1
        rows.append(
            dict(
                id=key,
                pool=row["pool"],
                family=row["family"],
                transition=transition,
                live_ranks=ranks,
                live_reason=b["reason"],
                selector=selection,
                available=handles,
                diagnostic_group=history[key]["group"] if manual else None,
                old_fields_changed=history[key]["changed"] if manual else None,
                reference_adjudicated=bool(ledger.resolution(key)),
            )
        )
    private = dict(
        cases=rows,
        families=[dict(pool=k[0], family=k[1], transitions=v) for k, v in sorted(families.items())],
    )
    with (folder / "diagnosis.json").open("x", encoding="utf8") as f:
        json.dump(private, f, indent=2)
    result = summary(ledger, labels)
    result["manual_links"] = sum(
        bool(s.get("url")) for k in labels for s in ledger.cases[k]["baseline"]["sources"]
    )
    result["historical_groups"] = Counter(g["group"] for g in history.values())
    result["nearby_negatives"] = Counter(
        r["baseline"]["status"]
        for r in ledger.cases.values()
        if r["pool"] == "probe" and not labels[r["parent"]]["in_scope"]
    )
    result["original_negative_reasons"] = Counter(
        ledger.cases[k]["baseline"]["reason"]
        for k, label in labels.items()
        if not label["in_scope"]
    )
    result["manual_families"] = sum(pool == "manual" for pool, _ in families)
    result["changed_manual_families"] = sum(
        pool == "manual" and any(x.split(" -> ")[0] != x.split(" -> ")[1] for x in transitions)
        for (pool, _), transitions in families.items()
    )
    with (folder / "aggregate.json").open("x", encoding="utf8") as f:
        json.dump(result, f, indent=2)
    ledger.close()


if __name__ == "__main__":
    analyze(Path(sys.argv[1]))
