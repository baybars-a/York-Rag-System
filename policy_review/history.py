"""Reconcile immutable manual summaries with freshly validated document identities."""

import csv
import json
import math
import re
from collections import Counter
from pathlib import Path
from statistics import median

ARMS = ("dense", "hybrid", "ce", "adaptive")
GROUPS = {
    "unlabelled_extract": 2,
    "labelled_extract": 15,
    "invalid_selection": 1,
    "gate_hit": 13,
    "gate_miss": 5,
    "negative_open": 12,
    "negative_closed": 28,
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique(rows, key):
    result = {}
    for row in rows:
        k = key(row)
        require(k not in result, f"Duplicate key {k}")
        result[k] = row
    return result


def read(path):
    with path.open(encoding="utf8", newline="") as f:
        reader = csv.DictReader(f)
        require(len(reader.fieldnames) == len(set(reader.fieldnames)), "Duplicate column")
        rows = list(reader)
        require(all(None not in r and None not in r.values() for r in rows), "Ragged CSV")
        return rows


def flag(s):
    require(s in ("True", "False"), "Bad boolean")
    return s == "True"


def recount(ranks, mode):
    pos = [r for r in ranks if flag(r["positive"])]
    neg = [r for r in ranks if not flag(r["positive"])]
    gain = sum(bool(r[mode]) and not r["hybrid"] for r in pos)
    loss = sum(not r[mode] and bool(r["hybrid"]) for r in pos)
    n = gain + loss
    return dict(
        hit=sum(bool(r[mode]) for r in pos),
        positive_refused=sum(not flag(r[mode + "_open"]) for r in pos),
        negative_open=sum(flag(r[mode + "_open"]) for r in neg),
        hit_open=sum(bool(r[mode]) and flag(r[mode + "_open"]) for r in pos),
        miss_open=sum(not r[mode] and flag(r[mode + "_open"]) for r in pos),
        gain_vs_hybrid=gain,
        loss_vs_hybrid=loss,
        paired_p=min(1, 2 * sum(math.comb(n, i) for i in range(min(gain, loss) + 1)) / 2**n),
    )


def classify(m, ranking):
    if not flag(m["positive"]):
        return "negative_open" if flag(ranking["ce_open"]) else "negative_closed"
    if m["status"] == "answer":
        return "labelled_extract" if flag(m["acceptable_file_present"]) else "unlabelled_extract"
    if m["reason"] == "invalid_selection":
        return "invalid_selection"
    require(m["reason"] == "gate", "Unexpected refusal type")
    return "gate_hit" if ranking["ce"] else "gate_miss"


def reconcile(folder, labels, manifest, linkable):
    manual = unique(read(folder / "manual.csv"), lambda r: r["id"])
    rank = unique(read(folder / "ranking.csv"), lambda r: (r["id"], int(r["depth"])))
    paired = json.loads((folder / "paired.json").read_text(encoding="utf8"))
    require(paired["snapshot"] == manifest["snapshot"], "Different snapshot")
    require(re.fullmatch("[0-9a-f]{64}", paired["fingerprint"]), "Missing fingerprint")
    require(manual.keys() == labels.keys(), "Missing or extra cases")
    require(set(rank) == {(i, k) for i in labels for k in [20, 40]}, "Missing or extra ranks")
    groups = {}
    for key, m in manual.items():
        item = labels[key]
        require(item["snapshot"] == paired["snapshot"], "Different label snapshot")
        for row in (m, rank[key, 20], rank[key, 40]):
            require(
                row["family"] == item["family"] and flag(row["positive"]) == item["in_scope"],
                "Family or answerability mismatch",
            )
        files = m["selected_files"].split()
        count, linked = int(m["spans"]), int(m["linked"])
        require(
            len(set(files)) == len(files) and set(files) <= manifest["sources"].keys(),
            "Unknown or duplicate selected file",
        )
        require(0 <= linked <= count and len(files) <= count, "Impossible source counts")
        links = set(files) & linkable
        require(
            len(links) <= linked
            and len(set(files) - links) <= count - linked
            and (not linked or links)
            and (count == linked or set(files) - links),
            "Inconsistent original link metadata",
        )
        if files:
            require(m["status"] == "answer" and m["reason"] == "extract", "Unexpected evidence")
            require(
                flag(m["acceptable_file_present"]) == bool(set(files) & set(item["source_files"])),
                "Inconsistent file match",
            )
        else:
            require(
                count == 0 and m["status"] == "refused" and not m["acceptable_file_present"],
                "Invalid refusal",
            )
        groups[key] = classify(m, rank[key, 20])
    for depth in (20, 40):
        rows = [rank[i, depth] for i in labels]
        for row in rows:
            for mode in ARMS:
                require(
                    row[mode] in ("", "1", "2", "3", "4", "5")
                    and (flag(row["positive"]) or not row[mode]),
                    "Invalid rank",
                )
        result = paired[str(depth)]
        require(result["summary"] == {m: recount(rows, m) for m in ARMS}, "Paired totals differ")
        require(
            math.isclose(median(float(r["ms"]) for r in rows), result["median_ms"], abs_tol=0.001),
            "Latency mismatch",
        )
    return manual, rank, paired, groups


def history(rows, manifest, meta, folder=Path("remediation")):
    labels = unique(rows, lambda r: r["id"])
    require(len(labels) == 76 and sum(r["in_scope"] for r in rows) == 36, "Expected manual sample")
    links = {m["source_id"] for m in meta if m.get("url")}
    a, b = [reconcile(p, labels, manifest, links) for p in (folder, folder / "repeat")]
    for _manual, rank, _paired, groups in (a, b):
        require(Counter(groups.values()) == GROUPS, "Unexpected group totals")
        require(
            sum(g == "gate_hit" and rank[k, 20]["ce"] == "1" for k, g in groups.items()) == 8,
            "Unexpected first ranks",
        )
    require(a[2]["fingerprint"] != b[2]["fingerprint"], "Expected distinct runs")
    cases = {}
    for i in labels:
        cases[i] = dict(
            group=a[3][i],
            repeat_group=b[3][i],
            before=a[0][i],
            repeat=b[0][i],
            ranks=[[r[i, 20], r[i, 40]] for r in (a[1], b[1])],
            changed=[
                k
                for k in ["status", "reason", "selected_files", "spans", "linked"]
                if a[0][i][k] != b[0][i][k]
            ],
        )
    return cases, [run[2] for run in (a, b)]
