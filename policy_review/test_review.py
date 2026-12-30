"""Offline contract checks. No model call and no write to a real review database."""

import json
import sqlite3
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from policy_review import history
from policy_review.candidate import missing_assessment
from policy_review.report import count_metric, summary
from policy_review.review import digest, outcome, parse
from policy_review.synthetic import SAMPLES, accept, approve, fixture, rate, reference, walkthrough


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.book = fixture()
        self.addCleanup(self.book.close)
        approve(self.book)
        self.case = "split"

    def freeze(self, item="split", author="fixture-author"):
        accept(self.book, author, item, reference(self.book, item, author))

    def vote(self, actor, stage="rating"):
        packet = rate(self.book, self.case, actor, stage)
        accept(self.book, actor, self.case, packet)

    def test_demo_all_seven_never_certifies(self):
        self.assertEqual(len(SAMPLES), 7)
        with patch("builtins.print"):
            walkthrough()

    def test_correct_page_omits_exception(self):
        self.freeze("exception")
        packet = rate(self.book, "exception", "reader")
        for alias, shown in packet["evidence"]["variants"].items():
            self.assertEqual(shown["sources"][0]["page"], "7")
            judgment = packet["response"][alias]
            self.assertEqual(judgment["excerpts"][0]["faithful"], "yes")
            self.assertEqual(judgment["coverage"]["maintenance"]["covered"], "no")
            self.assertEqual(judgment["material_omission"], "yes")

    def test_only_approved_sources_before_outputs(self):
        first = reference(self.book, self.case)
        self.assertEqual(set(first["evidence"]), {"question", "approved"})
        with self.assertRaises(ValueError):
            self.book.packet("rating", self.case, "reader")
        first["response"]["state"] = "disputed"
        accept(self.book, "fixture-author", self.case, first)
        with self.assertRaises(ValueError):
            self.book.packet("rating", self.case, "reader")
        self.freeze()
        trial = self.book.packet("rating", self.case, "reader")
        serialized = json.dumps(trial)
        for token in ("baseline", "candidate", "reader", "confidence", "score", "rank"):
            self.assertNotIn(token, serialized)
        self.assertEqual(len(trial["response"]), 2)
        second = self.book.packet("rating", self.case, "other")
        self.assertFalse(set(trial["response"]) & second["response"].keys())

    def test_only_explicit_current_import(self):
        doc = reference(self.book, self.case)
        with self.assertRaises(ValueError):
            self.book.submit(self.case, "fixture-author", doc)
        with self.assertRaises(ValueError):
            accept(self.book, "another", self.case, doc)
        wrong = deepcopy(doc)
        wrong["evidence"]["question"] = "different"
        with self.assertRaises(ValueError):
            accept(self.book, "fixture-author", self.case, wrong)
        accept(self.book, "fixture-author", self.case, doc)
        with self.assertRaises(ValueError):
            accept(self.book, "fixture-author", self.case, doc)
        with self.assertRaises(ValueError):
            parse('{"state":1,"state":2}')

    def test_bad_coordinates_and_dates(self):
        for field, value in (
            ("start", -1),
            ("end", True),
            ("quote", "wrong"),
            ("page", "8"),
            ("version", "old"),
            ("file", "unknown"),
        ):
            doc = reference(self.book, self.case)
            doc["response"]["clauses"]["supervision"]["locations"][0][field] = value
            with self.assertRaises(ValueError):
                accept(self.book, "fixture-author", self.case, doc)
        doc = reference(self.book, self.case)
        doc["response"]["effective_date"] = "yesterday"
        with self.assertRaises(ValueError):
            accept(self.book, "fixture-author", self.case, doc)

    def test_independence_and_superseding_revisions(self):
        self.freeze()
        for actor in ("fixture-author", "FIXTURE-AUTHOR"):
            with self.assertRaises(ValueError):
                self.book.packet("rating", self.case, actor)
        self.vote("one")
        with self.assertRaises(ValueError):
            self.book.packet("adjudication", self.case, "three")
        self.vote("two")
        with self.assertRaises(ValueError):
            self.book.packet("adjudication", self.case, "one")
        draft = rate(self.book, self.case, "three", "adjudication")
        self.assertEqual(len(draft["evidence"]["independent"]), 2)
        self.vote("one")
        with self.assertRaises(ValueError):
            accept(self.book, "three", self.case, draft)
        self.vote("three", "adjudication")
        self.assertIsNone(self.book.resolution(self.case))
        old = self.book.latest("adjudication", self.case)["binding"]
        self.vote("two")
        self.assertNotEqual(old, self.book.adjudication_binding(self.case))
        self.vote("three", "adjudication")
        self.assertEqual(
            self.book.db.execute(
                "SELECT count(*) FROM events WHERE stage='adjudication'"
            ).fetchone()[0],
            2,
        )
        with self.assertRaises(sqlite3.IntegrityError):
            self.book.db.execute("DELETE FROM events")

    def test_reference_changes_suspend_existing_votes(self):
        self.freeze()
        self.vote("one")
        ref = reference(self.book, self.case)
        ref["response"]["effective_date"] = "2027-03-01"
        accept(self.book, "fixture-author", self.case, ref)
        self.assertEqual(self.book.ratings(self.case), [])
        self.vote("one")
        self.book.cases[self.case]["question"] += " changed"
        with self.assertRaises(ValueError):
            self.book.ratings(self.case)

    def test_case_binding_changes_with_location_and_snapshot(self):
        self.freeze()
        self.vote("one")
        shown = self.book.cases[self.case]["baseline"]
        shown["sources"][0]["chunk_id"] = "new"
        self.assertEqual(self.book.ratings(self.case), [])
        self.book.stamp["snapshot"] = "next"
        with self.assertRaises(ValueError):
            self.book.reference(self.case)

    def test_disallow_unrelated_passage_indices_or_missing_ratings(self):
        self.freeze()
        for fail in ("missing", "wrong", "extra", "duplicate", "outcome"):
            doc = rate(self.book, self.case, "one")
            entry = next(iter(doc["response"].values()))
            if fail == "missing":
                entry["excerpts"].pop()
            if fail == "wrong":
                entry["coverage"]["maintenance"]["passages"] = [3]
            if fail == "duplicate":
                entry["coverage"]["maintenance"]["passages"] = [2, 2]
            if fail == "extra":
                entry["accuracy"] = 1
            if fail == "outcome":
                entry["appropriate_refusal"] = "yes"
            with self.assertRaises(ValueError):
                accept(self.book, "one", self.case, doc)

    def test_fidelity_alone_cannot_approve(self):
        for item in ("population", "date", "obsolete", "alternate", "split"):
            self.freeze(item)
            p = rate(self.book, item, "one")
            for alias, j in p["response"].items():
                shown = p["evidence"]["variants"][alias]
                ref = p["evidence"]["reference"]
                self.assertTrue(all(s["faithful"] == "yes" for s in j["excerpts"]))
                self.assertEqual(outcome(j, shown, ref)["complete"], item in ("alternate", "split"))
                j["excerpts"][0]["current"] = "unknown"
                self.assertIsNone(outcome(j, shown, ref)["complete"])

    def test_private_data_absent_and_pending_excluded(self):
        labels = {k: {"in_scope": True, "source_files": ["guide"]} for k in SAMPLES}
        result = summary(self.book, labels)
        self.assertEqual(result["candidate"]["unresolved_cases"], 7)
        self.assertNotIn("fraction", count_metric([None, True]))
        self.assertNotIn("fraction", count_metric([]))
        self.assertEqual(count_metric([True, False])["fraction"], 0.5)
        for token in ("fixture-owner", "trainee", "split", "guide", "workshop"):
            self.assertNotIn(token, json.dumps(result))
        self.assertNotEqual(digest("rule"), digest("new rule"))


class CandidateTests(unittest.TestCase):
    def test_only_narrow_gate_intervention(self):
        refusal = {"status": "refused", "reason": "gate", "sources": []}
        context = ["Religious conflicts for final exams and term work."]
        q = "A test overlaps a religious festival. Can I move the test?"
        result = missing_assessment(q, refusal, context)
        self.assertEqual(result["status"], "clarify")
        self.assertEqual(result["sources"], [])
        for reason in ("invalid_selection", "outside_snapshot", "model", "personal_lookup"):
            self.assertIsNone(missing_assessment(q, {**refusal, "reason": reason}, context))
        for text in (
            q.replace("test", "final exam"),
            q.replace("test", "midterm"),
            q.replace("religious", "music"),
            "How can I appeal?",
        ):
            self.assertIsNone(missing_assessment(text, refusal, context))
        self.assertIsNone(missing_assessment(q, refusal, []))
        self.assertIsNone(missing_assessment(q, refusal, ["religious finals", "term work"]))


class JoinTests(unittest.TestCase):
    def test_duplicate_key(self):
        with self.assertRaises(ValueError):
            history.unique([{"i": 1}, {"i": 1}], lambda x: x["i"])

    def test_exact_pairing_and_rejection(self):
        # Use a single internally consistent fixture and mutate only the in-memory rows.
        item = {
            "id": "x",
            "family": "group",
            "in_scope": True,
            "snapshot": "snap",
            "source_files": ["file"],
        }
        manual = dict(
            id="x",
            family="group",
            positive="True",
            selected_files="file",
            spans="1",
            linked="0",
            acceptable_file_present="True",
            status="answer",
            reason="extract",
        )
        ranking = [
            dict(id="x", depth=str(d), family="group", positive="True", ms="1") for d in (20, 40)
        ]
        for r in ranking:
            for arm in history.ARMS:
                r.update({arm: "1", arm + "_open": "True"})
        result = {
            "summary": {a: history.recount(ranking[:1], a) for a in history.ARMS},
            "median_ms": 1,
        }
        paired = dict(snapshot="snap", fingerprint="a" * 64)
        paired.update({"20": result, "40": result})

        def check(m, r):
            with (
                patch.object(history, "read", side_effect=[m, r]),
                patch.object(Path, "read_text", return_value=json.dumps(paired)),
            ):
                return history.reconcile(
                    Path("."), {"x": item}, {"snapshot": "snap", "sources": {"file": "rev"}}, set()
                )

        self.assertEqual(check([manual], ranking)[3], {"x": "labelled_extract"})
        for m, r in [
            ([], ranking),
            ([manual] * 2, ranking),
            ([manual], ranking[:1]),
            ([manual], ranking + ranking[:1]),
            ([manual], [*ranking[:1], {**ranking[1], "family": "reassigned"}]),
        ]:
            with self.assertRaises(ValueError):
                check(m, r)
        for field, val in [
            ("selected_files", "new"),
            ("positive", "False"),
            ("linked", "1"),
            ("acceptable_file_present", "False"),
        ]:
            with self.assertRaises(ValueError):
                check([{**manual, field: val}], ranking)
        paired["snapshot"] = "other"
        with self.assertRaises(ValueError):
            check([manual], ranking)


class IntegrityTests(unittest.TestCase):
    def test_stale_output_even_with_valid_source_revision(self):
        book = fixture()
        self.addCleanup(book.close)
        approve(book)
        item = "split"
        accept(book, "fixture-author", item, reference(book, item))
        form = rate(book, item, "a")
        shown = book.cases[item]["baseline"]
        shown["sources"][0]["chunk_id"] = "different-anchor"
        with self.assertRaises(ValueError):
            accept(book, "a", item, form)
        shown["sources"][0]["start"] += 1
        with self.assertRaises(ValueError):
            book.variants(item)

    def test_reapproval_invalidates_reference(self):
        book = fixture()
        self.addCleanup(book.close)
        approve(book)
        item = "date"
        accept(book, "fixture-author", item, reference(book, item))
        approve(book)
        with self.assertRaises(ValueError):
            book.reference(item)

    def test_inconsistent_admissibility_cannot_create_success(self):
        book = fixture()
        self.addCleanup(book.close)
        approve(book)
        item = "alternate"
        accept(book, "fixture-author", item, reference(book, item))
        packet = rate(book, item, "a")
        ref = packet["evidence"]["reference"]
        ref["alternatives"] = ["guide"]
        for alias, j in packet["response"].items():
            self.assertFalse(outcome(j, packet["evidence"]["variants"][alias], ref)["complete"])

    def test_probes_must_remain_with_related_cases(self):
        from policy_review.pools import check_partitions

        base = dict(
            question="may I?",
            family="one",
            scenarios=["permission"],
            split="development",
            source_files=["guide"],
        )
        other = dict(
            question="what now?",
            family="two",
            scenarios=["other"],
            split="future",
            source_files=["manual"],
        )
        check_partitions([base, other])
        for field in ("question", "family", "scenarios", "source_files"):
            with self.assertRaises(ValueError):
                check_partitions([base, {**other, field: base[field]}])

    def test_no_signoff_from_incomplete_votes(self):
        book = fixture()
        self.addCleanup(book.close)
        approve(book)
        item = "split"
        accept(book, "fixture-author", item, reference(book, item))
        for actor in ("a", "b"):
            accept(book, actor, item, rate(book, item, actor))
        self.assertIsNone(book.latest("adjudication", item))
        self.assertIsNone(book.resolution(item))

    def test_different_rater_gets_no_other_ratings(self):
        book = fixture()
        self.addCleanup(book.close)
        approve(book)
        item = "split"
        accept(book, "fixture-author", item, reference(book, item))
        accept(book, "a", item, rate(book, item, "a"))
        self.assertNotIn("independent", rate(book, item, "b")["evidence"])
        with self.assertRaises(ValueError):
            reference(book, item, "b")
