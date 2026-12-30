"""Read saved run JSON and the source constant only. Run from the UniQnA root."""

import ast
import json
from collections import Counter
from pathlib import Path

root = Path("../york-rag-eval/results")


def read(name):
    run = json.loads((root / name / "results.json").read_text(encoding="utf-8"))
    rows = {q["id"]: q for q in run["queries"]}
    if len(rows) != len(run["queries"]):
        raise AssertionError("Duplicate row ID")
    meta = run["metadata"]
    print(
        name,
        meta["dataset_hash"],
        meta["adapter_config"].get("index"),
        meta["adapter_config"].get("commit"),
    )
    if name != "retrieval-only":
        if not (
            meta["dataset_hash"] == "4871a12b4b6b4513"
            and meta["adapter_config"]["index"] == "2864:aef6c2c51d9cbbf5"
        ):
            raise AssertionError("Mismatched dataset or index")
    return rows


b, f = read("baseline"), read("full-judged")
if b.keys() != f.keys():
    raise AssertionError("Different item IDs")
if not (
    all((b[k]["question"], b[k]["answerable"]) == (f[k]["question"], f[k]["answerable"]) for k in b)
):
    raise AssertionError("Question or answerability mismatch")
print(
    "rows, distinct normalized questions",
    len(f),
    len({" ".join(q["question"].casefold().split()) for q in f.values()}),
)
for data in (b, f):
    rows = list(data.values())
    print("answerable, abstained", Counter((x["answerable"], x["abstained"]) for x in rows))
    print("matched expected decision", sum(x["answerable"] != x["abstained"] for x in rows))
print("changed retrieval lists", sum(b[k]["retrieved_ids"] != f[k]["retrieved_ids"] for k in f))
print(
    "changed decisions by answerability",
    Counter(f[k]["answerable"] for k in f if b[k]["abstained"] != f[k]["abstained"]),
)

tree = ast.parse(Path("src/llm/generator.py").read_text(encoding="utf-8"))
msg = next(
    ast.literal_eval(n.value)
    for n in tree.body
    if isinstance(n, ast.Assign)
    and any(getattr(t, "id", None) == "REFUSAL_MESSAGE" for t in n.targets)
)


def shape(text):
    text = text.strip()
    if text == msg:
        return "exact"
    if msg.casefold() not in text.casefold():
        return "absent"
    rest = text.casefold().replace(msg.casefold(), "")
    return "extra letters" if any(c.isalpha() for c in rest) else "decoration only"


print(
    "flagged text by group",
    Counter((x["answerable"], shape(x["answer"])) for x in f.values() if x["abstained"]),
)
print(
    "mixed IDs",
    [k for k, x in f.items() if x["abstained"] and shape(x["answer"]) == "extra letters"],
)

read("retrieval-only")
if not (all(not b[k]["abstained"] for k in f if b[k]["abstained"] != f[k]["abstained"])):
    raise AssertionError("Unexpected refusal to acceptance transition")
print(
    Counter(
        x["correctness"].__str__()[:30]
        for x in f.values()
        if x["answerable"] and not x["abstained"]
    )
)
