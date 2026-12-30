"""Guarded local stream capture. Write private data only inside the disposable copy."""

import asyncio
import json
import os
import socket
import uuid
from pathlib import Path
from time import perf_counter
from types import SimpleNamespace
from unittest.mock import patch

from policy_review.candidate import missing_assessment
from policy_review.components import components
from policy_review.history import history, require, unique

PORT = 19753


def guard():
    root = Path.cwd().resolve()
    require(
        not (root / ".git").exists()
        and root == Path(Path(".review-export").read_text(encoding="utf8")).resolve()
        and root.parent.name.startswith("uq-review-")
        and root == Path(__file__).resolve().parents[1],
        "Disposable project required",
    )
    for path in ("data/index", "data/documents", "runs"):
        require(Path(path).resolve() == root / path, "Storage outside export")


def save(path, value):
    with path.open("x", encoding="utf8") as f:
        json.dump(value, f, ensure_ascii=False, allow_nan=False, indent=2)


def catalog(manifest, data):
    from src.ingestion.document_loader import load_documents
    from src.ingestion.snapshot import inventory, provenance

    root = Path("data/documents")
    require(
        inventory(root) == manifest["sources"] and provenance(root) == manifest["provenance"],
        "Stale sources or provenance",
    )
    pages = {}
    for doc in load_documents(str(root)):
        name = Path(doc.metadata["file_path"]).relative_to(root).as_posix()
        page = str(doc.metadata.get("page_number", "N/A"))
        doc_pages = pages.setdefault(name, {"version": manifest["sources"][name], "pages": {}})[
            "pages"
        ]
        require(page not in doc_pages, "Duplicate source page")
        doc_pages[page] = doc.page_content
    require(set(pages) == set(manifest["sources"]), "Missing source")
    for m, text in zip(data["metadatas"], data["documents"], strict=True):
        doc = pages[m["source_id"]]
        original = doc["pages"][str(m.get("page_number", "N/A"))]
        require(
            doc["version"] == m["revision"]
            and m["snapshot"] == manifest["snapshot"]
            and original[m["start"] : m["end"]] == text,
            "Anchor mismatch",
        )
    return pages


def validate_output(out, pages, anchors, snapshot):
    sources = out["sources"]
    require(
        out["refused"] == (out["status"] == "refused")
        and bool(sources) == (out["status"] == "answer"),
        "Stale sources",
    )
    for s in sources:
        m = anchors[s["chunk_id"]]
        name = m["source_id"]
        page = s["page_number"]
        original = pages[name]["pages"][str(page)]
        require(
            m["snapshot"] == snapshot == s["snapshot"]
            and page == m.get("page_number", "N/A")
            and s["file_name"] == name
            and s.get("title", "") == m.get("title", "")
            and s.get("url") == m.get("url")
            and 0 <= s["start"] <= m["start"] < m["end"] <= s["end"] <= len(original)
            and original[s["start"] : s["end"]] == s["text_preview"],
            "Source mismatch",
        )
    if sources:
        require(
            out["answer"]
            == "\n\n".join(f"[{i}] {s['text_preview']}" for i, s in enumerate(sources, 1)),
            "Wrong display",
        )


def synchronous(query, chunks, raw):
    """Control the model boundary only. The production synchronous validator still runs."""
    from src.llm import generator

    response = SimpleNamespace(
        choices=[SimpleNamespace(finish_reason="stop", message=SimpleNamespace(content=raw))]
    )
    with patch.object(generator._client.chat.completions, "create", return_value=response) as call:
        sync = generator.generate_answer(query, chunks)
        require(call.call_count == int(raw is not None), "Selector invocation changed")
    return sync


def capture(client, api, query, pipeline):
    trace = {}
    retrieve = pipeline.retrieve
    tokens = api.stream_tokens

    def record(*args, **kwargs):
        trace["result"] = retrieve(*args, **kwargs)
        return trace["result"]

    def stream(*args):
        trace["parts"] = []
        for part in tokens(*args):
            trace["parts"].append(part)
            yield part

    with patch.object(pipeline, "retrieve", record), patch.object(api, "stream_tokens", stream):
        start = perf_counter()
        response = client.post("/chat", json={"query": query})
        elapsed = (perf_counter() - start) * 1000
    require(response.status_code == 200, "Failed chat")
    events = []
    for block in response.text.strip().split("\n\n"):
        event, data = block.split("\n")
        events.append((event.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    require(
        [e for e, _ in events if e in ("error", "done")] == ["done"] and events[-1][0] == "done",
        "No unique terminal result",
    )
    out = events[-1][1]
    require(
        [d["sources"] for e, d in events if e == "sources"] == [out["sources"]]
        and "".join(d["text"] for e, d in events if e == "token") == out["answer"],
        "Stream mismatch",
    )
    r = trace.get("result", {})
    chunks = r.get("final_chunks", [])
    raw = "".join(trace["parts"]) if "parts" in trace else None
    require(synchronous(query, chunks, raw) == out, "Synchronous and streamed payloads differ")
    start = perf_counter()
    alternative = missing_assessment(
        query,
        out,
        (
            c.metadata.get("_context", (0, c.text))[1]
            for c in chunks
            if not c.metadata.get("_incomplete")
        ),
    )
    extra = (perf_counter() - start) * 1000
    if alternative:
        alternative = {**out, **alternative, "refused": False, "decided_by": "experimental"}
    return dict(
        baseline=out,
        candidate=alternative or out,
        raw=raw,
        shared_ms=elapsed,
        increment_ms=extra,
        trace={
            k: [dict(id=c.chunk_id, score=float(c.score)) for c in r.get(k, [])]
            for k in ("bm25_results", "vector_results", "fused_results", "final_chunks")
        },
    )


def run(model):
    from fastapi.testclient import TestClient

    import api.main as api
    from src.config.settings import settings
    from src.evaluation.identity import checked_rows
    from src.ingestion import snapshot

    require(
        settings.ollama_host == f"http://127.0.0.1:{PORT}"
        and settings.llm_model == model["name"]
        and settings.confidence_threshold == 0.3
        and not settings.adaptive_rerank
        and not settings.rerank_skip_on_agreement
        and settings.top_k_retrieve == 20
        and settings.top_k_rerank == 6
        and Path(settings.index_root).resolve() == Path("data/index").resolve(),
        "Unexpected settings",
    )
    manifest = snapshot.current()
    data = snapshot.records(manifest)
    anchors = unique(data["metadatas"], lambda m: m["chunk_id"])
    rows = checked_rows("runs/v2/manual.json")
    old, paired = history(rows, manifest, data["metadatas"])
    pages = catalog(manifest, data)
    probes = json.loads(Path("policy_review/probes.json").read_text(encoding="utf8"))
    by_id = unique(rows, lambda x: x["id"])
    items = [
        dict(id=r["id"], family=r["family"], question=r["question"], pool="manual") for r in rows
    ]
    for parent, questions in probes.items():
        for n, q in enumerate(questions, 1):
            items.append(
                dict(
                    id=f"{parent}.{n}",
                    question=q,
                    family=by_id[parent]["family"],
                    pool="probe",
                    parent=parent,
                )
            )
    unique(items, lambda x: x["id"])
    stamp = components(rows, manifest, model, probes)
    stamp["run"] = uuid.uuid4().hex
    dest = Path("runs/applicability") / stamp["run"]
    dest.mkdir(parents=True)
    save(dest / "manifest.json", stamp)
    save(dest / "catalog.json", pages)
    save(dest / "history.json", dict(cases=old, paired=paired))
    save(dest / "anchors.json", anchors)
    save(dest / "labels.json", by_id)
    api.settings.api_shared_secret = ""
    with TestClient(api.app) as client, (dest / "cases.jsonl").open("x", encoding="utf8") as f:
        pipeline = api.get_pipeline()
        require(pipeline._generation == manifest["generation"], "Generation changed")
        for item in items:
            result = capture(client, api, item["question"], pipeline)
            for arm in ("baseline", "candidate"):
                validate_output(result[arm], pages, anchors, stamp["snapshot"])
            require(snapshot.current() == manifest, "Index changed mid-run")
            print(
                json.dumps({**item, **result}, ensure_ascii=False, allow_nan=False),
                file=f,
                flush=True,
            )
            print(
                "CASE",
                item["id"],
                result["baseline"]["status"],
                result["candidate"]["status"],
                flush=True,
            )
    save(dest / "complete.json", {"cases": len(items), "run": stamp["run"]})
    print("Completed", dest)


async def main():
    from remediation.local_services import model_server

    guard()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", PORT))
    host = f"http://127.0.0.1:{PORT}"
    os.environ.update(
        OLLAMA_HOST=host,
        OLLAMA_NO_CLOUD="1",
        OLLAMA_KEEP_ALIVE="60s",
        NO_PROXY="127.0.0.1,localhost",
        TESTING="1",
    )
    async with model_server(PORT) as client:
        models = (await client.get(host + "/api/tags")).raise_for_status().json()["models"]
        model = next(m for m in models if m["name"] == "llama3.2:3b")
        await asyncio.to_thread(run, {k: model[k] for k in ("name", "digest")})


if __name__ == "__main__":
    asyncio.run(main())
