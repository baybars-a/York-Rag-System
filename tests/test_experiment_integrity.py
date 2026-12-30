import json
from unittest.mock import Mock

import pytest

from scripts import calibrate_gate
from src.evaluation import identity
from src.ingestion import snapshot
from src.llm.generator import gate_decision
from src.retrieval.rrf_fusion import rrf_fusion
from src.retrieval.scored import ScoredChunk, ScoreType


def test_cache_load_at_identical_k(monkeypatch, tmp_path):
    data = [
        {"id": "x", "family": "a", "question": "Q1", "in_scope": True, "source_files": ["A"]},
        {"id": "y", "family": "b", "question": "Q2", "in_scope": False, "source_files": []},
    ]
    monkeypatch.setattr(snapshot, "current", lambda: {"snapshot": "v1"})
    monkeypatch.setattr(identity, "checked_rows", lambda path: data)
    file = tmp_path / "cache.json"
    key = identity.fingerprint(data, 5, identity.grouped_folds(data, 2))
    file.write_text(json.dumps({"key": key, "k": 5, "rows": ["old"]}))
    monkeypatch.setattr(calibrate_gate, "CACHE_PATH", str(file))
    rebuild = Mock(return_value=["new"])
    monkeypatch.setattr(calibrate_gate, "build_cache", rebuild)
    assert calibrate_gate.load_or_build("labels", 5, False, 2) == ["old"]
    rebuild.assert_not_called()
    data[0]["source_files"] = ["B"]
    assert calibrate_gate.load_or_build("labels", 5, False, 2) == ["new"]
    assert rebuild.call_args.args[2] != key


def test_quarantine_and_families(tmp_path):
    rows = [
        {
            "id": str(i),
            "provenance": "generated",
            "question": q,
            "source_files": [name],
            "in_scope": True,
        }
        for i, (q, name) in enumerate(
            [
                ("One?", "a.txt"),
                ("one? ", "b.txt"),
                ("Reassessment", "fee_2022.txt"),
                ("File", "fee_2025.txt"),
                ("What do I do?", "pets.txt"),
            ]
        )
    ]
    kept = identity.group_rows(rows, str(tmp_path / "out.json"))
    assert [r["id"] for r in kept] == ["2", "3", "4"]
    assert kept[0]["family"] == kept[1]["family"]
    assert any(0 in f and 1 in f for f in identity.grouped_folds(kept, 2))
    queue = json.loads((tmp_path / "out.review.json").read_text())
    assert len(queue) == 5 and [r["id"] for r in queue if r["reason"] == "conflict"] == ["0", "1"]


@pytest.mark.parametrize(
    ("cosine", "refused"), [(None, True), (0, True), (0.44, True), (0.85, False)]
)
def test_fallback_requires_evidence(cosine, refused):
    sparse = ScoredChunk("example", {}, 0.0, ScoreType.BM25, "id")
    dense = [] if cosine is None else [sparse.rescored(cosine, ScoreType.COSINE)]
    assert gate_decision(rrf_fusion([sparse], dense))[0] is refused
    assert gate_decision(rrf_fusion([], []))[0]


def test_unknown_timing_is_not_free():
    from scripts.decide_components import _paired_compare

    result = _paired_compare("stage", [["a"]], [["a"]], [{"a"}], 1, None)
    assert result["cost_ms_per_query"] is None
    assert result["verdict"] == "UNDECIDED"


def test_generation_requires_literal_span():
    from scripts.generate_eval_set_v2 import _reject_reason

    quote = "Each enrollee must obtain written consent before taking any additional modules."
    item = {
        "question": "Can I register for more courses without my advisor's approval?",
        "quote": quote,
    }
    assert _reject_reason(item, quote) is None
    assert _reject_reason(item, quote.lower()) == "SPAN:not_verbatim"


def test_metadata_controls_provenance_and_sign(tmp_path, monkeypatch):
    from scripts import eval_set_stats as stats

    a, b = tmp_path / "first.jsonl", tmp_path / "second.jsonl"
    for path in (a, b):
        path.touch()

    def describe(path, _sources):
        manual = path == a
        value = 0.5 if manual else 0.25
        return dict(
            path=str(path),
            kind=["manual" if manual else "generated"],
            n=1,
            documents_covered=1,
            questions_per_document=1,
            duplicates=0,
            mean_overlap=value,
            overlap_ci=[value, value],
            median_overlap=value,
            mean_question_chars=30,
        )

    monkeypatch.setattr(stats, "_source_text_by_file", lambda: {})
    monkeypatch.setattr(stats, "describe", describe)
    stats.main([b, a], str(tmp_path))
    report = (tmp_path / "eval_set_stats.md").read_text(encoding="utf8")
    assert "Lower generated mean" in report and "-0.250" in report
