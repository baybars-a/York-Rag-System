import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

import api.main as api
from src.llm.generator import REFUSAL_MESSAGE, generate_answer
from src.retrieval.scored import ScoredChunk

CASES = json.loads(Path(__file__).with_name("outcomes.json").read_text())
Q = "How can I borrow an item from the library?"
DOC = ScoredChunk(
    "Borrow library items with your campus card.",
    {"file_name": "library.pdf", "chunk_id": "abc", "page_number": 7, "snapshot": "v2"},
    0.9,
)


@pytest.fixture
def client(monkeypatch):
    p = MagicMock()
    p.vector_store.get_collection_count.return_value = 1
    p.retrieve.return_value = {"final_chunks": [DOC]}
    monkeypatch.setattr(api, "_pipeline", p)
    monkeypatch.setattr(api.settings, "api_shared_secret", "")
    return TestClient(api.app)


@pytest.mark.parametrize(("label", "raw", "expected"), CASES)
def test_outcomes(client, label, raw, expected):
    raw = raw.replace("{refusal}", REFUSAL_MESSAGE)
    with patch("src.llm.generator._client") as llm:
        llm.chat.completions.create.return_value.choices[0].message.content = raw
        sync = generate_answer(Q, [DOC])
    with patch.object(api, "stream_tokens", return_value=iter([raw[:21], raw[21:]])):
        response = client.post("/chat", json={"query": Q})
    frames = [
        (b.splitlines()[0][7:], json.loads(b.splitlines()[1][6:]))
        for b in response.text.strip().split("\n\n")
    ]
    assert [e for e, d in frames if e in ("done", "error")] == ["done"]
    last = frames[-1][1]
    assert sync["status"] == last["status"] == expected
    assert last["answer"] == sync["answer"] == "".join(d["text"] for e, d in frames if e == "token")
    assert last["sources"] == sync["sources"]
    if expected == "answer":
        assert DOC.text in last["answer"] and last["sources"][0]["page_number"] == 7
    else:
        assert not last["sources"] and "dean" not in response.text
        if expected == "refused":
            assert last["answer"] == REFUSAL_MESSAGE


def test_unavailable(client):
    api._pipeline.bm25_index.is_ready = False
    for path in ["/chat", "/search"]:
        assert client.post(path, json={"query": Q}).status_code == 503


def test_capacity(client):
    with patch.object(api._model_semaphore, "acquire", return_value=False):
        assert client.post("/chat", json={"query": Q}).status_code == 503


def test_ask_for_scope(client):
    for question in ["What is the deadline for that?", "Can I appeal?", "May I contest this?"]:
        with patch.object(api, "stream_tokens", side_effect=AssertionError):
            res = client.post("/chat", json={"query": question})
        assert '"status": "clarify"' in res.text


def test_upstream_reset_and_recovery(client, monkeypatch):
    def broken(*args):
        yield "unverified instruction"
        raise ConnectionResetError()

    monkeypatch.setattr(api, "stream_tokens", broken)
    response = client.post("/chat", json={"query": Q})
    assert response.text.count("event: error") == 1
    assert "event: done" not in response.text and "unverified" not in response.text
    monkeypatch.setattr(api, "stream_tokens", lambda *args: iter([REFUSAL_MESSAGE]))
    assert client.post("/chat", json={"query": Q}).text.count("event: done") == 1


def test_timeout_closes_active_response_and_frees_capacity(client, monkeypatch):
    from threading import BoundedSemaphore, Event

    released = Event()
    capacity = BoundedSemaphore(1)

    def blocked(*args):
        api.active_stream.get()["close"] = released.set
        yield "early"
        released.wait(2)

    monkeypatch.setattr(api, "_model_semaphore", capacity)
    monkeypatch.setattr(api, "stream_tokens", blocked)
    monkeypatch.setattr(api, "_TURN_TIMEOUT_SECONDS", 0.08)
    body = client.post("/chat", json={"query": Q}).text
    assert released.is_set()
    assert body.count("event: error") == 1 and "timeout" in body and "early" not in body
    assert capacity.acquire(timeout=1)
    capacity.release()


def test_personal_data_requests_stop_before_retrieval(client):
    from src.llm.generator import preflight

    query = "Please share the mailing address of an employee"
    with patch.object(api._pipeline, "retrieve", side_effect=AssertionError):
        body = client.post("/chat", json={"query": query}).text
        sync = generate_answer(query, [DOC])
    assert '"personal_lookup"' in body and sync["status"] == "refused"
    assert preflight("How do I update my mailing address?") is None
