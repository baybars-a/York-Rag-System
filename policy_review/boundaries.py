"""Exercise frozen selections through the actual API, Next.js and history in a test export."""

import asyncio
import os
import secrets
import shutil
import socket
import sys
from pathlib import Path

import httpx

from policy_review.history import require
from policy_review.replay import guard, save
from policy_review.store import load
from remediation.local_services import checked, process, ready

WEB = "http://127.0.0.1:19759"
API = "http://127.0.0.1:19758"


def subset(ledger):
    return [
        r
        for r in ledger.cases.values()
        if (
            r["baseline"]["status"] == "answer"
            or r["baseline"] != r["candidate"]
            or r["id"] in ("hw21", "oos07")
        )
    ]


def serve(folder):
    import uvicorn

    import api.main as api
    from policy_review.candidate import missing_assessment
    from src.ingestion import snapshot
    from src.llm.generator import Outcome
    from src.retrieval.context import with_context
    from src.retrieval.pipeline import RetrievalPipeline
    from src.retrieval.scored import ScoredChunk

    ledger, _ = load(folder)
    rows = {r["question"]: r for r in subset(ledger)}
    manifest = snapshot.current()
    require(manifest["generation"] == ledger.stamp["generation"], "Changed export")
    data = snapshot.records(manifest)
    anchors = {
        m["chunk_id"]: (m, t) for m, t in zip(data["metadatas"], data["documents"], strict=True)
    }

    def frozen(self, query, **kwargs):
        chunks = []
        for hit in rows[query]["trace"]["final_chunks"]:
            meta, text = anchors[hit["id"]]
            chunks.append(ScoredChunk(text, meta, hit["score"]))
        return {"final_chunks": with_context(self.bm25_index, chunks)}

    def tokens(query, chunks):
        raw = rows[query]["raw"]
        require(raw is not None, "Unexpected selector request")
        yield raw[:12]
        yield raw[12:]

    original = api._run_turn
    seen = set()

    def turn(pipeline, req, state, stage):
        result = original(pipeline, req, state, stage)
        row = rows[req.query]
        require(result.payload() == row["baseline"], "Changed production result")
        if req.query in seen and row["baseline"] != row["candidate"]:
            contexts = (
                c.metadata.get("_context", (0, c.text))[1]
                for c in frozen(pipeline, req.query)["final_chunks"]
                if not c.metadata.get("_incomplete")
            )
            answer = missing_assessment(req.query, result.payload(), contexts)
            require(answer and answer["answer"] == row["candidate"]["answer"], "Candidate drift")
            return Outcome(**answer, confidence=result.confidence)
        seen.add(req.query)
        return result

    RetrievalPipeline.retrieve = frozen
    api.stream_tokens = tokens
    api._run_turn = turn
    uvicorn.run(api.app, host="127.0.0.1", port=19758, access_log=False)


async def exercise(folder):
    ledger, _ = load(folder)
    turns = []
    for row in subset(ledger):
        for arm in ("baseline", "candidate"):
            if arm == "candidate" and row[arm] == row["baseline"]:
                continue
            out = row[arm]
            turns.append(
                dict(
                    query=row["question"],
                    answer=out["answer"].strip(),
                    status=out["status"],
                    sources=out["sources"],
                    reason=out["reason"],
                )
            )
    require(0 < len(turns) <= 30, "Check authenticated turn budget")
    for port in (19757, 19758, 19759):
        with socket.socket() as s:
            s.bind(("127.0.0.1", port))
    os.environ.pop("TESTING", None)
    os.environ.update(
        OLLAMA_HOST="http://127.0.0.1:19757",
        RAG_API_URL=API,
        API_SHARED_SECRET=secrets.token_urlsafe(32),
        AUTH_URL=WEB,
        AUTH_SECRET=secrets.token_urlsafe(32),
        NO_PROXY="127.0.0.1,localhost",
        DATABASE_URL=f"file:./test-{secrets.token_hex(16)}.db",
    )
    expected = folder / ("browser-" + secrets.token_hex(8) + ".json")
    save(expected, turns)
    shutil.copyfile("policy_review/boundaries.mjs", "web/policy-boundaries.mjs")
    await checked("node", "scripts/database.mjs", cwd="web", timeout=120)
    async with (
        httpx.AsyncClient(trust_env=False) as client,
        process(
            sys.executable,
            "-B",
            "-m",
            "policy_review.boundaries",
            str(folder),
            "serve",
            quiet=False,
        ) as api,
        process(
            "node",
            "node_modules/next/dist/bin/next",
            "start",
            "-H",
            "127.0.0.1",
            "-p",
            "19759",
            cwd="web",
        ) as web,
    ):
        await ready(client, API + "/health", api)
        await ready(client, WEB, web)
        await checked(
            "node", "policy-boundaries.mjs", str(expected.resolve()), cwd="web", timeout=480
        )


if __name__ == "__main__":
    guard()
    path = Path(sys.argv[1]).resolve()
    require(path.parent == Path("runs/applicability").resolve(), "Use isolated replay data")
    if sys.argv[2:] == ["serve"]:
        serve(path)
    else:
        asyncio.run(exercise(path))
