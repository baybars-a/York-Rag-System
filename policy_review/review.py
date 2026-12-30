"""Offline review ledger and blinded forms. No model, network or database server."""

import hashlib
import json
import secrets
import sqlite3
from datetime import date

from policy_review.history import require, unique

ARMS = ("baseline", "candidate")
DIMENSIONS = (
    "material_omission",
    "contradiction",
    "appropriate_clarification",
    "appropriate_refusal",
    "unsupported_guidance",
)
SOURCE_CHECKS = ("faithful", "current", "applicable")
STATES = ("yes", "no", "unknown")
DECISIONS = ("answer", "refused", "clarify")


def digest(data):
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()
    ).hexdigest()


def fields(record, keys):
    require(isinstance(record, dict) and set(record) == set(keys), "Unexpected or missing fields")


def text(value):
    require(isinstance(value, str) and bool(value.strip()), "Expected non-empty text")


def strings(values):
    require(isinstance(values, list), "Expected list")
    for v in values:
        text(v)
    require(len(values) == len(set(values)), "Duplicate entry")


def object_keys(pairs):
    result = {}
    for k, v in pairs:
        require(k not in result, "Duplicate JSON key")
        result[k] = v
    return result


def parse(data):
    return json.loads(data, object_pairs_hook=object_keys)


def check_span(documents, span):
    fields(span, ("file", "page", "version", "start", "end", "quote"))
    doc = documents.get(span["file"])
    require(doc and span["version"] == doc["version"], "Unapproved source or changed revision")
    page = doc["pages"].get(span["page"])
    left, right = span["start"], span["end"]
    require(
        page is not None
        and type(left) is int
        and type(right) is int
        and 0 <= left < right <= len(page)
        and page[left:right] == span["quote"],
        "Invalid page, position or quote",
    )
    text(span["quote"])


def display(out, catalog):
    sources = []
    for s in out["sources"]:
        name = s["file_name"]
        span = dict(
            file=name,
            page=str(s["page_number"]),
            version=catalog[name]["version"],
            start=s["start"],
            end=s["end"],
            quote=s["text_preview"],
        )
        check_span(catalog, span)
        sources.append(
            {
                **span,
                "anchor": s["chunk_id"],
                "title": s.get("title", ""),
                "url": s.get("url"),
                "section": s.get("section_id", ""),
            }
        )
    require(
        out["status"] in DECISIONS and (out["status"] == "answer") == bool(sources),
        "Inconsistent displayed outcome",
    )
    text(out["answer"])
    if sources:
        require(
            out["answer"] == "\n\n".join(f"[{i}] {s['quote']}" for i, s in enumerate(sources, 1)),
            "Displayed excerpt changed",
        )
    return dict(status=out["status"], answer=out["answer"].strip(), sources=sources)


def validate_reference(ref, approved):
    fields(
        ref,
        (
            "state",
            "intended",
            "population",
            "effective_date",
            "alternatives",
            "clauses",
            "exceptions",
            "missing_facts",
            "rationale",
        ),
    )
    text(ref["rationale"])
    require(ref["state"] in ("frozen", "disputed", "unresolved"), "Bad reference state")
    require(ref["intended"] in DECISIONS + ("unknown",), "Bad outcome")
    for field in ("alternatives", "exceptions", "missing_facts"):
        strings(ref[field])
    require(set(ref["alternatives"]) <= approved.keys(), "Unapproved alternative")
    require(
        isinstance(ref["effective_date"], str) and isinstance(ref["population"], str),
        "Population and effective date must be text",
    )
    if ref["effective_date"]:
        require(
            date.fromisoformat(ref["effective_date"]).isoformat() == ref["effective_date"],
            "Use YYYY-MM-DD",
        )
    require(isinstance(ref["clauses"], dict), "Expected clause map")
    for code, clause in ref["clauses"].items():
        text(code)
        fields(clause, ("requirement", "locations"))
        text(clause["requirement"])
        require(
            isinstance(clause["locations"], list) and clause["locations"], "Locate every clause"
        )
        for span in clause["locations"]:
            check_span(approved, span)
            require(span["file"] in ref["alternatives"], "Source missing from allowed list")
    if ref["state"] == "frozen":
        text(ref["population"])
        text(ref["effective_date"])
        require(ref["intended"] != "unknown", "Resolve intended outcome before freezing")
        if ref["intended"] == "answer":
            require(ref["clauses"] and ref["alternatives"], "A positive reference needs evidence")
        if ref["intended"] == "clarify":
            require(ref["missing_facts"], "Specify the missing fact")


def blank_judgment(shown, ref):
    excerpts = [dict.fromkeys(SOURCE_CHECKS, "unknown") for _ in shown["sources"]]
    coverage = {k: {"covered": "unknown", "passages": []} for k in ref["clauses"]}
    return dict(
        excerpts=excerpts, coverage=coverage, notes="", **dict.fromkeys(DIMENSIONS, "unknown")
    )


def validate_judgment(j, shown, ref):
    fields(j, (*DIMENSIONS, "notes", "coverage", "excerpts"))
    text(j["notes"])
    for name in DIMENSIONS:
        relevant = {
            "appropriate_refusal": "refused",
            "appropriate_clarification": "clarify",
            "unsupported_guidance": "answer",
            "material_omission": "answer",
            "contradiction": "answer",
        }[name] == shown["status"]
        require(j[name] in (STATES if relevant else ("na",)), f"Check {name} or mark na")
    checks = j["excerpts"]
    require(
        isinstance(checks, list) and len(checks) == len(shown["sources"]), "Missing passage rating"
    )
    for rating in checks:
        fields(rating, SOURCE_CHECKS)
        require(all(v in STATES for v in rating.values()), "Invalid passage rating")
    fields(j["coverage"], ref["clauses"])
    for row in j["coverage"].values():
        fields(row, ("covered", "passages"))
        ids = row["passages"]
        require(row["covered"] in (STATES if checks else ("na",)), "Bad coverage flag")
        require(
            isinstance(ids, list)
            and all(type(i) is int and 1 <= i <= len(checks) for i in ids)
            and len(ids) == len(set(ids)),
            "Invalid displayed evidence pointer",
        )
        require(row["covered"] != "yes" or ids, "Coverage needs a displayed passage")


def outcome(j, shown, ref):
    """Summarize only explicit human dispositions. Unknowns remain unknown."""
    if shown["status"] == "refused":
        return {
            "inappropriate_refusal": {"yes": False, "no": True, "unknown": None}[
                j["appropriate_refusal"]
            ]
        }
    if shown["status"] == "clarify":
        return {
            "appropriate_clarification": {"yes": True, "no": False, "unknown": None}[
                j["appropriate_clarification"]
            ]
        }
    required = [v for e in j["excerpts"] for v in e.values()] + [
        c["covered"] for c in j["coverage"].values()
    ]
    adverse = [j[k] for k in ("material_omission", "contradiction", "unsupported_guidance")]
    complete = None
    if "unknown" not in required + adverse:
        complete = (
            ref["intended"] == "answer"
            and "no" not in required
            and "yes" not in adverse
            and all(s["file"] in ref["alternatives"] for s in shown["sources"])
        )
    return {
        "complete": complete,
        "unsupported": {"yes": True, "no": False, "unknown": None}[j["unsupported_guidance"]],
    }


class Ledger:
    """Private SQLite event history. The operator distributes individual forms offline."""

    def __init__(self, path, stamp, pages, cases):
        self.stamp = stamp
        self.pages = pages
        self.cases = unique(cases, lambda r: r["id"])
        self.catalog_id = digest(pages)
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS events(
                seq INTEGER PRIMARY KEY, at_utc TEXT DEFAULT CURRENT_TIMESTAMP,
                stage TEXT NOT NULL, actor TEXT NOT NULL, item TEXT NOT NULL,
                binding TEXT NOT NULL, data TEXT NOT NULL);
            CREATE TRIGGER IF NOT EXISTS immutable_update BEFORE UPDATE ON events
                BEGIN SELECT RAISE(ABORT,'append only'); END;
            CREATE TRIGGER IF NOT EXISTS immutable_delete BEFORE DELETE ON events
                BEGIN SELECT RAISE(ABORT,'append only'); END;
        """)

    def close(self):
        self.db.close()

    def latest(self, stage, item, actor=None):
        row = self.db.execute(
            """SELECT * FROM events WHERE stage=? AND item=?
              AND (? IS NULL OR actor=?) ORDER BY seq DESC LIMIT 1""",
            (stage, item, actor, actor),
        ).fetchone()
        return None if row is None else dict(dict(row), data=parse(row["data"]))

    def append(self, stage, item, actor, binding, data):
        return self.db.execute(
            "INSERT INTO events(stage,item,actor,binding,data) VALUES(?,?,?,?,?)",
            (stage, item, actor, binding, json.dumps(data, ensure_ascii=False, allow_nan=False)),
        ).lastrowid

    def source_binding(self):
        return digest([self.stamp["run"], self.stamp["snapshot"], self.catalog_id])

    def approval(self):
        event = self.latest("sources", "*")
        require(event and event["binding"] == self.source_binding(), "Source approval needed")
        return event

    def reference_binding(self, item):
        case = self.cases[item]
        return digest(
            [
                self.source_binding(),
                self.approval()["seq"],
                item,
                case["question"],
                case["family"],
                case["pool"],
            ]
        )

    def reference(self, item):
        e = self.latest("reference", item)
        require(
            e and e["binding"] == self.reference_binding(item) and e["data"]["state"] == "frozen",
            "Frozen current reference required",
        )
        return e

    def variants(self, item):
        case = self.cases[item]
        result = {}
        for arm in ARMS:
            require(
                all(s["snapshot"] == self.stamp["snapshot"] for s in case[arm]["sources"]),
                "Stale displayed snapshot",
            )
            result[arm] = display(case[arm], self.pages)
        return result

    def review_binding(self, item):
        return digest(
            [self.reference_binding(item), self.reference(item)["seq"], self.variants(item)]
        )

    def ratings(self, item):
        binding = self.review_binding(item)
        actors = self.db.execute(
            "SELECT DISTINCT actor FROM events WHERE stage='rating' AND item=? ORDER BY actor",
            (item,),
        )
        latest = [self.latest("rating", item, row[0]) for row in actors]
        return [r for r in latest if r["binding"] == binding]

    def adjudication_binding(self, item):
        votes = self.ratings(item)
        require(len(votes) >= 2, "Two independent ratings required")
        return digest([self.review_binding(item), [v["seq"] for v in votes]])

    def resolution(self, item):
        e = self.latest("adjudication", item)
        if not e or self.stamp.get("synthetic"):
            return None
        try:
            if e["binding"] == self.adjudication_binding(item):
                return e["data"]
        except ValueError:
            pass
        return None

    def check_role(self, stage, item, actor):
        # Issuing a form already exposes the evidence, even before it is returned.
        assignments = {
            parse(r[0])["stage"]
            for r in self.db.execute(
                "SELECT data FROM events WHERE item=? AND actor=? AND stage IN ('issue',"
                "'assignment')",
                (item, actor),
            )
        }
        require(not assignments.difference({stage}), "Different role already assigned on this case")

    def packet(self, stage, item, actor):
        """Issue an opaque randomized assignment. Assignment keys never leave this database."""
        text(actor)
        require(actor == actor.strip().casefold(), "Use a canonical lower-case local reviewer ID")
        require(stage in ("sources", "reference", "rating", "adjudication"), "Unknown stage")
        self.check_role(stage, item, actor)
        mapping = {}
        if stage == "sources":
            require(item == "*", "Source approval covers the catalog")
            binding = self.source_binding()
            evidence = {name: doc["version"] for name, doc in self.pages.items()}
            form = {"documents": [], "rationale": ""}
        elif stage == "reference":
            require(
                not self.latest("assignment", item, actor),
                "A previously exposed reviewer cannot write this reference",
            )
            binding = self.reference_binding(item)
            evidence = {
                "question": self.cases[item]["question"],
                "approved": self.approval()["data"]["documents"],
            }
            form = dict(
                state="unresolved",
                intended="unknown",
                population="",
                effective_date="",
                alternatives=[],
                clauses={},
                exceptions=[],
                missing_facts=[],
                rationale="",
            )
        else:
            require(
                not self.db.execute(
                    """SELECT 1 FROM events WHERE item=? AND actor=? AND stage='reference'""",
                    (item, actor),
                ).fetchone(),
                "Reference author cannot rate or adjudicate",
            )
            if stage == "rating":
                require(not self.latest("adjudication", item, actor), "Adjudicator cannot rate")
            else:
                require(not self.latest("rating", item, actor), "Rater cannot adjudicate")
            binding = (
                self.review_binding(item) if stage == "rating" else self.adjudication_binding(item)
            )
            ref = self.reference(item)["data"]
            shown = self.variants(item)
            order = list(ARMS)
            secrets.SystemRandom().shuffle(order)
            mapping = {secrets.token_hex(10): arm for arm in order}
            evidence = {
                "question": self.cases[item]["question"],
                "reference": ref,
                "variants": {alias: shown[k] for alias, k in mapping.items()},
            }
            if stage == "adjudication":
                evidence["independent"] = [
                    {alias: r["data"][k] for alias, k in mapping.items()}
                    for r in self.ratings(item)
                ]
            form = {}
            for alias, k in mapping.items():
                j = blank_judgment(shown[k], ref)
                for field in DIMENSIONS:
                    if (
                        (field == "appropriate_refusal" and shown[k]["status"] != "refused")
                        or (
                            field == "appropriate_clarification" and shown[k]["status"] != "clarify"
                        )
                        or (
                            field not in ("appropriate_refusal", "appropriate_clarification")
                            and shown[k]["status"] != "answer"
                        )
                    ):
                        j[field] = "na"
                if not shown[k]["sources"]:
                    for c in j["coverage"].values():
                        c["covered"] = "na"
                form[alias] = j
        packet = dict(
            stage=stage, token=secrets.token_hex(16), evidence=evidence, response=form, attest=False
        )
        assignment = dict(
            mapping=mapping,
            token=packet["token"],
            stage=stage,
            evidence=digest(evidence),
            original=evidence,
            parent=self.parent(stage, item, actor),
        )
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            self.check_role(stage, item, actor)
            self.append("assignment" if mapping else "issue", item, actor, binding, assignment)
        return packet

    def parent(self, stage, item, actor):
        previous = self.latest(stage, item, actor if stage == "rating" else None)
        return previous["seq"] if previous else None

    def submit(self, item, actor, packet):
        fields(packet, ("stage", "token", "evidence", "response", "attest"))
        stage = packet["stage"]
        require(packet["attest"] is True, "Explicit reviewer attestation required")
        kind = "assignment" if stage in ("rating", "adjudication") else "issue"
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            self.check_role(stage, item, actor)
            issue = self.latest(kind, item, actor)
            require(
                issue
                and issue["data"]["stage"] == stage
                and issue["data"]["token"] == packet["token"]
                and issue["data"]["evidence"] == digest(packet["evidence"])
                and issue["data"]["parent"] == self.parent(stage, item, actor),
                "Stale or altered form",
            )
            data = packet["response"]
            if stage == "sources":
                binding = self.source_binding()
                fields(data, ("documents", "rationale"))
                text(data["rationale"])
                strings(data["documents"])
                require(
                    data["documents"] and set(data["documents"]) <= self.pages.keys(),
                    "Specify approved source files",
                )
            elif stage == "reference":
                binding = self.reference_binding(item)
                approved = {k: self.pages[k] for k in self.approval()["data"]["documents"]}
                validate_reference(data, approved)
            else:
                binding = (
                    self.review_binding(item)
                    if stage == "rating"
                    else self.adjudication_binding(item)
                )
                mapping = issue["data"]["mapping"]
                fields(data, mapping)
                data = {arm: data[alias] for alias, arm in mapping.items()}
                shown = self.variants(item)
                for arm in ARMS:
                    validate_judgment(data[arm], shown[arm], self.reference(item)["data"])
            require(binding == issue["binding"], "Changed review inputs")
            return self.append(stage, item, actor, binding, data)
