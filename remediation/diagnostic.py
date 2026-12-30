"""Exercise the production stream on a fresh local server, using already installed weights."""

import asyncio
import json
import os
import socket
import sys
from pathlib import Path
from time import perf_counter as now

from local_services import check_export, model_server

check_export()
questions = [
    "What's the process to appeal or reappraise a grade?",
    "What is the deadline for that?",
    "Can I bring my dog to campus?",
    "How can I get an exam accommodation for a disability and "
    "request a religious observance rescheduling?",
    "Can I appeal?",
    "Can I get a grade reapraisal at York?",
    "Can I take a pass/fail course without changing my GPA?",
    "What is tomorrow's weather forecast?",
    "Which 2024-25 international student handbook deadlines are guaranteed to apply in 2030?",
    "Which grading scheme applies if a faculty handbook and a Senate memo give different grades?",
    "What are the different ways my final grade may change after a reappraisal?",
    "What's the process to appeal or reappraise a grade?",
]
questions.extend(
    [
        "A religious observance conflicts with my December final examination. "
        "How far in advance must I first contact my course director to reschedule it?",
        "Can a pet accompany me during work hours on campus?",
        "How much notice should I give my instructor for a religious conflict with a midterm?",
        "How do I request a grade reappraisal if my course director is unavailable?",
        "Do I need a permit to serve alcohol on campus?",
        "How do I report a potential conflict of interest as an employee?",
    ]
)
port = 19753
with socket.socket() as sock:
    sock.bind(("127.0.0.1", port))
base = f"http://127.0.0.1:{port}"
os.environ.update(
    OLLAMA_HOST=base,
    OLLAMA_NO_CLOUD="1",
    NO_PROXY="127.0.0.1,localhost",
    TESTING="1",
    OLLAMA_KEEP_ALIVE="30s",
)
out = Path(os.environ.get("DIAGNOSTIC_DIR", "audit-run"))
if out.resolve().parent != Path.cwd() or out.is_symlink():
    raise ValueError("Output must be a direct subdirectory of the export")
out.mkdir(exist_ok=True)


def run():
    t = now()
    from fastapi.testclient import TestClient

    import api.main as app

    if app.settings.ollama_host != base:
        raise RuntimeError("Expected isolated Ollama")
    app.settings.api_shared_secret = ""
    manual = "--manual" in sys.argv
    if manual:
        from src.evaluation.identity import checked_rows

        items = checked_rows("runs/v2/manual.json")
    else:
        items = [{"id": str(i), "question": q} for i, q in enumerate(questions, 1)]
    with (
        TestClient(app.app) as client,
        (out / ("manual.jsonl" if manual else "answers.jsonl")).open("w", encoding="utf8") as file,
    ):
        print(
            "AUDIT startup",
            now() - t,
            client.get("/health").json()["index_ready"],
            flush=True,
        )
        for item in items:
            i, q = item["id"], item["question"]
            events = []
            t = now()
            original = app.stream_tokens
            gen = []

            def timed(*args, original=original, gen=gen):
                g = now()
                try:
                    yield from original(*args)
                finally:
                    gen.append(now() - g)

            app.stream_tokens = timed
            try:
                r = client.post("/chat", json={"query": q})
            finally:
                app.stream_tokens = original
            for block in r.text.strip().split("\n\n"):
                event, data = block.split("\n")
                events.append((event[7:], json.loads(data[6:])))
            if [ev for ev, _ in events if ev in ("done", "error")] != ["done"]:
                raise AssertionError(f"Invalid terminal sequence for {i}")
            result = dict(
                i=i,
                q=q,
                elapsed=round(now() - t, 3),
                generation=gen,
                code=r.status_code,
                answer="".join(d["text"] for e, d in events if e == "token"),
                last=events[-1],
                sources=next((d for e, d in events if e == "sources"), {}),
            )
            print(json.dumps(result), file=file, flush=True)
            print("CASE", i, result["elapsed"], result["last"][1]["status"], flush=True)


async def main():
    async with model_server(port):
        await asyncio.to_thread(run)


asyncio.run(main())
