"""Produce blinded reviewer data locally and publish counts only."""

from collections import Counter
from statistics import median

from policy_review.review import ARMS, outcome


def count_metric(values):
    result = dict(
        eligible=len(values),
        yes=values.count(True),
        no=values.count(False),
        pending=values.count(None),
    )
    if values and not result["pending"]:
        result["fraction"] = result["yes"] / len(values)
    return result


def summary(ledger, labels):
    cases = [r for r in ledger.cases.values() if r["pool"] == "manual"]
    probes = [r for r in ledger.cases.values() if r["pool"] == "probe"]
    result = {
        "manual_n": len(cases),
        "probe_n": len(probes),
        "development_only": True,
        "synthetic": bool(ledger.stamp.get("synthetic")),
    }
    for group, items in (("manual", cases), ("probes", probes)):
        result[group + "_transitions"] = dict(
            Counter(r["baseline"]["status"] + " -> " + r["candidate"]["status"] for r in items)
        )
    for arm in ARMS:
        answers = []
        positive = []
        refused = []
        clarifications = []
        unsupported = []
        unresolved = 0
        matches = 0
        spans = 0
        durations = []
        for row in cases:
            item = row["id"]
            shown = row[arm]
            label = labels[item]
            human = ledger.resolution(item)
            scores = {}
            if human:
                scores = outcome(
                    human[arm], ledger.variants(item)[arm], ledger.reference(item)["data"]
                )
            if not scores or None in scores.values():
                unresolved += 1
            if shown["status"] == "answer":
                answers.append(scores.get("complete"))
                unsupported.append(scores.get("unsupported"))
                spans += len(shown["sources"])
                matches += bool(
                    set(label["source_files"]) & {s["file_name"] for s in shown["sources"]}
                )
            if shown["status"] == "refused":
                refused.append(scores.get("inappropriate_refusal"))
            if shown["status"] == "clarify":
                clarifications.append(scores.get("appropriate_clarification"))
            if label["in_scope"]:
                positive.append(scores.get("complete") if shown["status"] == "answer" else False)
            durations.append(row["shared_ms"] + (row["increment_ms"] if arm == "candidate" else 0))
        result[arm] = dict(
            complete_among_positives=count_metric(positive),
            complete_among_displayed=count_metric(answers),
            inappropriate_refusals=count_metric(refused),
            appropriate_clarifications=count_metric(clarifications),
            unsupported_guidance=count_metric(unsupported),
            unresolved_cases=unresolved,
            matched_files=matches,
            displayed_spans=spans,
            latency_ms={
                "median": round(median(durations), 3),
                "p95_nearest_rank": round(sorted(durations)[(95 * len(durations) - 1) // 100], 3),
                "maximum": round(max(durations), 3),
            },
        )
    result["additional_median_ms"] = round(median(r["increment_ms"] for r in cases), 6)
    return result
