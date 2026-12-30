"""Run inside the disposable Compose export. Supply a unique -p via the environment."""

import asyncio
import json
import os
import re
import socket
from pathlib import Path

from local_services import check_export, checked, model_server, ready

WEB = "http://127.0.0.1:19760"


async def probe(client):
    await ready(client, WEB + "/api/auth/session", deadline=75)
    response = await client.post(
        WEB + "/api/chat",
        json={"query": "What is the weather tomorrow?"},
        headers={"Origin": WEB},
        timeout=80,
    )
    response.raise_for_status()
    out = json.loads(response.text.split("event: done\ndata: ")[1].strip())
    if out["status"] != "refused" or out["sources"]:
        raise AssertionError("Expected a refusal without evidence")
    print("PASS guest", flush=True)


async def main():
    check_export()
    project = os.environ["COMPOSE_PROJECT_NAME"]
    if not re.fullmatch("uqfix[a-z0-9]+", project) or os.environ["AUTH_URL"] != WEB:
        raise ValueError("Expected dedicated project and loopback origin")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 19756))

    async def compose(*args):
        await checked(
            "docker",
            "compose",
            "-p",
            project,
            "-f",
            "docker-compose.yml",
            "-f",
            str(Path(__file__).with_name("host-model.yml")),
            *args,
            timeout=390,
        )

    async with model_server(19756) as client:
        await compose("up", "--no-build", "--pull", "never", "-d", "web")
        await compose("logs", "--tail", "4", "init")
        await probe(client)
        await compose("run", "--rm", "--no-deps", "init")
        await compose("restart", "api", "web")
        await compose("up", "--no-build", "--pull", "never", "--wait", "web")
        await probe(client)


if __name__ == "__main__":
    asyncio.run(main())
