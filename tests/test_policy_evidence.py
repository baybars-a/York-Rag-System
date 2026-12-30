"""Snapshot-specific clause regressions. These assertions belong only in tests."""

import logging
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from src.chunking.chunker import chunk_documents
from src.llm.generator import (
    REFUSAL_MESSAGE,
    build_sources,
    clarification,
    finalize,
    generate_answer,
)
from src.llm.query_rewriter import rewrite_query
from src.retrieval.chunk import Chunk
from src.retrieval.context import with_context
from src.retrieval.scored import ScoredChunk

SELECT = '{"decision":"answer","passages":["P1"]}'


@pytest.mark.parametrize(
    ("prefix", "questions", "target", "conditions"),
    [
        (
            "080_grade",
            ["How do I request a grade reappraisal?", "Can a final grade be lowered?"],
            "department or unit",
            [
                "first contact the course director",
                "but not oral work",
                "raised, lowered, or confirmed",
                "whichever is later",
                "next available business day",
                "exceptions",
                "procedural irregularity",
                "Faculty",
            ],
        ),
        (
            "124_pets",
            ["Can I bring my dog to campus?", "What if I bring a pet during work hours?"],
            "during work hours",
            [
                "working animals, not pets",
                "should not bring",
                "at all times",
                "physical control",
                "non-immunized",
            ],
        ),
        (
            "003_academic",
            [
                "How do I reschedule a December final examination for religious observance?",
                "How much notice for a religious conflict during term work?",
            ],
            "not less than 14",
            [
                "December or April",
                "students contact the course director",
                "21 days prior",
                "cannot be made",
                "uncomfortable",
                "other than Final Examinations",
                "14 days of the start of a term",
                "earliest opportunity",
            ],
        ),
        ("159_the_sale", ["What are the conditions for alcohol service?"], "alcohol", ["alcohol"]),
    ],
)
def test_conditions_are_kept(prefix, questions, target, conditions):
    path = next(Path("data/documents").glob(prefix + "*.txt"))
    text = path.read_text(encoding="utf8")
    rows = chunk_documents([Chunk(text, {"snapshot": "fixture", "file_name": path.name})])
    bm = SimpleNamespace(
        metadatas=[r.metadata for r in rows], documents=[r.page_content for r in rows]
    )
    r = next(r for r in rows if target in r.page_content)
    hits = with_context(bm, [ScoredChunk(r.page_content, r.metadata, 0.9)])
    for q in questions:
        out = finalize(q, hits, SELECT, 0.9)
        assert out.status == "answer"
        source = out.sources[0]
        assert out.answer == "[1] " + text[source["start"] : source["end"]]
        for condition in conditions:
            assert condition in out.answer


@pytest.mark.parametrize(
    "question",
    [
        "Can I appeal?",
        "How can I challenge that?",
        "What is the deadline for that?",
        "I need exam accommodations for disability and religious observance.",
        "Can I reschedule an examination due to a religious conflict?",
        "Which of these rules will still apply in a future year?",
        "Do different faculty and Senate rules apply?",
    ],
)
def test_scope(question):
    result = clarification(question)
    assert (
        result and result.status == "clarify" and not result.sources and result.answer.endswith("?")
    )


def test_handles_and_quoted_evidence():
    other = ScoredChunk("Vehicle permits", {"snapshot": "stable"}, 0.95, chunk_id="a")
    source = ScoredChunk(
        "Library users saw the message “" + REFUSAL_MESSAGE + "” on the form.",
        {"snapshot": "stable"},
        0.00001,
        chunk_id="b",
    )
    question = "How do library users find the form?"
    assert finalize(question, [other, source], SELECT, 0.95).status == "refused"
    assert len(build_sources([other, source], 0.5)) == 1
    out = finalize(question, [other, source], SELECT.replace("P1", "P2"), 0.95)
    assert out.status == "answer" and out.sources[0]["chunk_id"] == "b"
    assert out.answer == "[1] " + source.text


def test_queries_do_not_reach_routine_logs(capsys, caplog):
    marker = "PRIVATE_MARKER_X62"
    loggers = [logging.getLogger("src.llm." + name) for name in ["generator", "query_rewriter"]]
    for logger in loggers:
        logger.addHandler(caplog.handler)
    with (
        patch("src.llm.generator._client") as llm,
        patch("src.llm.query_rewriter._client") as rewrite,
    ):
        rewrite.chat.completions.create.return_value.choices[0].message.content = (
            marker + "-rewrite"
        )
        llm.chat.completions.create.return_value.choices[0].message.content = SELECT
        q = rewrite_query(marker)
        assert q == marker + "-rewrite"
        generate_answer(q, [ScoredChunk("library", {"snapshot": "test"}, 1, chunk_id="a")])
    for logger in loggers:
        logger.removeHandler(caplog.handler)
    assert any("Answer evaluated" in r.message for r in caplog.records)
    assert any("Query rewritten" in r.message for r in caplog.records)
    captured = capsys.readouterr()
    assert marker not in caplog.text + captured.out + captured.err + str(
        [vars(r) for r in caplog.records]
    )


@pytest.mark.parametrize(
    "q",
    [
        "Have I been accepted to the program?",
        "What was my balance last month?",
        "When is the 2031 payment deadline?",
        "What's Westland University's payment deadline?",
        "What is the phone number for payment services?",
    ],
)
def test_static_policy_is_not_a_directory_account_or_calendar(q):
    c = ScoredChunk(
        "Date of next review: 2031\nProgram payment deadline and balance.",
        {"snapshot": "test"},
        0.95,
        chunk_id="a",
    )
    assert finalize(q, [c], SELECT, 0.95).reason == "outside_snapshot"
    out = finalize("What does the program payment policy cover?", [c], SELECT, 0.95)
    assert out.status == "answer"
