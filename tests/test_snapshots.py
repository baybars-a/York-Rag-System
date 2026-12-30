import json

import pytest

from src.chunking.chunker import chunk_documents, get_tokenizer
from src.config.settings import settings
from src.evaluation.identity import checked_rows
from src.ingestion import snapshot
from src.retrieval.chunk import Chunk
from src.retrieval.pipeline import RetrievalPipeline


def test_windows_preserve_text_and_fit_headings():
    text = (
        "# "
        + "Section " * 90
        + "\nÉCOLE York\nFee\tAmount\nTravel\t$50\nMeals\t$25 🙂\n"
        + "A word " * 250
    )
    chunks = chunk_documents([Chunk(text, {"file_type": "md", "file_name": "test.md"})])
    for c in chunks:
        assert c.page_content == text[c.metadata["start"] : c.metadata["end"]]
        assert len(get_tokenizer().encode(c.page_content)) <= settings.chunk_size + 2
    assert any("ÉCOLE York\nFee\tAmount" in c.page_content for c in chunks)
    assert chunks[-1].metadata["end"] == len(text)


@pytest.mark.e2e
def test_same_text_on_distinct_pdf_pages(tmp_path):
    from src.vectorstore.chroma_store import ChromaVectorStore

    docs = [Chunk("Same page text", {"file_name": "a.pdf", "page_number": i}) for i in [1, 2]]
    chunks = chunk_documents(docs)
    vector = ChromaVectorStore(path=str(tmp_path / "pages"))
    vector.add_documents(chunks, batch_size=1)
    assert len(set(vector.collection.get()["ids"])) == 2
    assert sorted(m["page_number"] for m in vector.collection.get()["metadatas"]) == [1, 2]


@pytest.mark.e2e
def test_paired_publication_and_rollback(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "index_root", str(tmp_path / "index"))
    d = tmp_path / "docs"
    d.mkdir()
    fee = d / "fee.txt"
    housing = d / "housing.txt"
    fee.write_text("Fee is forty dollars.")
    housing.write_text("Housing starts in September.")
    first = snapshot.publish(d)
    reader = RetrievalPipeline()

    def check(n, expected):
        bm, v = reader.pair()
        actual = v.collection.get()
        assert len(bm.documents) == len(actual["ids"]) == n
        assert set(bm.documents) == set(actual["documents"]) == set(expected)
        assert {c.text for c in reader.retrieve("fee")["vector_results"]} == set(expected)
        assert {c.text for c in bm.query("housing")} == set(expected)

    check(2, [fee.read_text(), housing.read_text()])
    assert snapshot.publish(d) == first
    check(2, [fee.read_text(), housing.read_text()])
    fee.write_text("Fee is fifty dollars.")
    second = snapshot.publish(d)
    check(2, [fee.read_text(), housing.read_text()])
    housing.unlink()
    with pytest.raises(ValueError, match="Confirm"):
        snapshot.publish(d)
    last = snapshot.publish(d, ("housing.txt",))
    check(1, [fee.read_text()])
    (d / "bad.pdf").write_bytes(b"broken")
    with pytest.raises(ValueError, match="Unreadable"):
        snapshot.publish(d)
    assert snapshot.current() == last
    (d / "bad.pdf").unlink()
    fee.rename(d / "price.txt")
    with monkeypatch.context() as m:

        def interrupted(*args):
            raise InterruptedError

        m.setattr(snapshot, "activate", interrupted)
        with pytest.raises(InterruptedError):
            snapshot.publish(d, ("fee.txt",))
    assert snapshot.current() == last
    renamed = snapshot.publish(d, ("fee.txt",))
    assert reader.retrieve("fee")["vector_results"][0].file_name == "price.txt"
    snapshot.rollback(second["generation"])
    check(2, ["Fee is fifty dollars.", "Housing starts in September."])
    snapshot.rollback(renamed["generation"])
    assert RetrievalPipeline().vector_store.get_collection_count() == 1
    path = tmp_path / "labels.json"
    meta = reader.pair()[0].metadatas[0]
    row = {
        "id": "a",
        "schema": "document-v2",
        "snapshot": renamed["snapshot"],
        "source_files": ["price.txt"],
        "relevant_chunk_ids": [meta["chunk_id"]],
        "in_scope": True,
    }
    negative = {**row, "id": "b", "in_scope": False, "source_files": [], "relevant_chunk_ids": []}
    path.write_text(json.dumps([row, negative]))
    assert len(checked_rows(str(path))) == 2
    for ids in [[], ["unknown"], [meta["chunk_id"], "unknown"]]:
        path.write_text(json.dumps([{**row, "relevant_chunk_ids": ids}]))
        with pytest.raises(ValueError, match="Incompatible"):
            checked_rows(str(path))

    from fastapi.testclient import TestClient

    import api.main as api

    monkeypatch.setattr(api, "_pipeline", reader)
    monkeypatch.setattr(api.settings, "api_shared_secret", "")
    monkeypatch.setattr(api, "check_llm_available", lambda: (False, "offline"))
    client = TestClient(api.app)
    assert client.get("/health").status_code == 200
    (snapshot.directory(renamed) / "bm25" / "documents.json").unlink()
    assert client.get("/health").status_code == 503
    for endpoint in ["/search", "/chat"]:
        assert client.post(endpoint, json={"query": "fees"}).status_code == 503
