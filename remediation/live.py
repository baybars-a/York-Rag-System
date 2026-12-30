"""Run real and controlled browser cases against private child processes in an export."""

import asyncio
import os
import secrets
import socket
import sys
from pathlib import Path

from local_services import check_export, checked, model_server, process, ready

MODES = ("live", "restart", "fixtures", "missing-model", "missing-index")
API = "http://127.0.0.1:19758"
WEB = "http://127.0.0.1:19759"


async def verify(client, mode):
    env = os.environ.copy()
    if mode.startswith("missing"):
        env["OLLAMA_HOST"] = "http://127.0.0.1:19754"
    if mode == "missing-index":
        env["INDEX_ROOT"] = "empty-index"
    args = ["-m", "api.main"]
    if mode == "fixtures":
        args = [str(Path(__file__).with_name("fixtures.py"))]
    expected = 503 if mode == "missing-index" else 200
    async with process(sys.executable, *args, env=env) as api:
        health = await ready(client, API + "/health", api, expected=expected)
        if expected == 200:
            available = health.json()["llm_available"]
            print("model", available, flush=True)
            if available != (mode != "missing-model"):
                raise AssertionError("Unexpected model health")
        if mode.startswith("missing"):
            for endpoint in ["/search", "/chat"]:
                result = await client.post(
                    API + endpoint,
                    json={"query": "Can I bring my dog to campus?"},
                    headers={"x-api-key": env["API_SHARED_SECRET"]},
                    timeout=50,
                )
                if result.status_code != expected:
                    raise AssertionError(f"{endpoint} returned {result.status_code}")
                if mode == "missing-model" and endpoint == "/chat":
                    if b"event: error" not in result.content:
                        raise AssertionError("Missing terminal error")
                print(mode, endpoint, result.status_code, flush=True)
        await checked("node", "verify.mjs", mode, cwd="web", timeout=480)


async def main():
    check_export()
    modes = sys.argv[1:] or MODES
    if set(modes).difference(MODES) or not Path("web/verify.mjs").is_file():
        raise ValueError("Check requested modes and copy browser.mjs to web/verify.mjs")
    for port in (19754, 19757, 19758, 19759):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", port))
    os.environ.pop("TESTING", None)
    os.environ.update(
        OLLAMA_HOST="http://127.0.0.1:19757",
        OLLAMA_NO_CLOUD="1",
        OLLAMA_KEEP_ALIVE="15s",
        NO_PROXY="127.0.0.1,localhost",
        API_SHARED_SECRET=secrets.token_urlsafe(32),
        API_HOST="127.0.0.1",
        API_PORT="19758",
        RAG_API_URL=API,
        AUTH_URL=WEB,
        AUTH_SECRET=secrets.token_urlsafe(32),
        DATABASE_URL=f"file:./test-{secrets.token_hex(16)}.db",
    )
    await checked("node", "scripts/database.mjs", cwd="web", timeout=90)
    async with (
        model_server(19757) as client,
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
        await ready(client, WEB, web)
        for mode in modes:
            await verify(client, mode)


if __name__ == "__main__":
    asyncio.run(main())
