"""Read an isolated replay and keep working files outside the distributable reports."""

from pathlib import Path

from policy_review.history import require
from policy_review.review import Ledger, parse


def read(path):
    return parse(path.read_text(encoding="utf8"))


def load(folder):
    from policy_review.replay import validate_output

    stamp = read(folder / "manifest.json")
    completed = read(folder / "complete.json")
    require(stamp["run"] == folder.name == completed["run"], "Mismatched run")
    pages = read(folder / "catalog.json")
    labels = read(folder / "labels.json")
    rows = [
        parse(line) for line in (folder / "cases.jsonl").read_text(encoding="utf8").splitlines()
    ]
    require(
        len(rows) == completed["cases"] and all(r["pool"] in {"manual", "probe"} for r in rows),
        "Incomplete or unsupported pool",
    )
    require(
        {r["id"] for r in rows if r["pool"] == "manual"} == labels.keys() and len(labels) == 76,
        "Unexpected development IDs",
    )
    for r in rows:
        if r["pool"] == "manual":
            label = labels[r["id"]]
            require(
                label["snapshot"] == stamp["snapshot"]
                and label["family"] == r["family"]
                and label["question"] == r["question"],
                "Changed case or label",
            )
    ledger = Ledger(folder / "private.sqlite", stamp, pages, rows)
    anchors = read(folder / "anchors.json")
    for key, row in ledger.cases.items():
        ledger.variants(key)
        for arm in ("baseline", "candidate"):
            validate_output(row[arm], pages, anchors, stamp["snapshot"])
    return ledger, labels


def local_output(folder, name):
    require(Path(name).name == name and name.endswith(".json"), "Local JSON filename expected")
    out = folder / "forms"
    out.mkdir(exist_ok=True)
    require(out.resolve() == folder.resolve() / "forms", "Unexpected forms path")
    target = out / name
    require(
        target.resolve() == out.resolve() / name and not target.is_symlink(), "Unexpected form path"
    )
    return target
