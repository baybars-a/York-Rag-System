"""Bounded child lifetimes and local-only probes for the disposable replay tools."""

import asyncio
import os
import shutil
import sys
from contextlib import asynccontextmanager
from pathlib import Path

import httpx


def check_export():
    if Path(".git").exists() or not Path("tests/outcomes.json").is_file():
        raise RuntimeError("Run in a disposable export of the repaired project")


@asynccontextmanager
async def process(program, *args, cwd=None, quiet=True, env=None):
    check_export()
    if program not in ("docker", "ollama", "node", sys.executable):
        raise ValueError("Unexpected executable")
    path = shutil.which(program)
    if (
        not path
        or not Path(path).is_absolute()
        or (program != sys.executable and Path(path).resolve().is_relative_to(Path.cwd()))
    ):
        raise RuntimeError(f"Expected an installed {program} executable outside the export")
    output = asyncio.subprocess.DEVNULL if quiet else None
    child = await asyncio.create_subprocess_exec(
        path, *args, cwd=cwd, env=env, stdout=output, stderr=output
    )
    try:
        yield child
    finally:
        if child.returncode is None:
            try:
                child.terminate()
                await asyncio.wait_for(child.wait(), 20)
            except ProcessLookupError:
                await child.wait()
            except TimeoutError:
                child.kill()
                await child.wait()


async def checked(*args, timeout, cwd=None):
    async with process(*args, cwd=cwd, quiet=False) as child:
        if await asyncio.wait_for(child.wait(), timeout):
            raise RuntimeError(f"{args[0]} failed with exit code {child.returncode}")


async def ready(client, url, child=None, expected=200, deadline=240):
    if not url.startswith("http://127.0.0.1:"):
        raise ValueError("Expected loopback URL")
    loop = asyncio.get_running_loop()
    start = loop.time()
    while loop.time() - start < deadline:
        if child is not None and child.returncode is not None:
            raise RuntimeError(url + " startup failed")
        try:
            resp = await client.get(url, timeout=7)
        except httpx.TransportError:
            await asyncio.sleep(0.5)
            continue
        if resp.status_code != expected:
            raise AssertionError(f"{url} returned {resp.status_code}, expected {expected}")
        print("up", url, expected, round(loop.time() - start, 2), flush=True)
        return resp
    raise TimeoutError(url)


@asynccontextmanager
async def model_server(port):
    base = f"http://127.0.0.1:{port}"
    env = dict(os.environ, OLLAMA_HOST=base, OLLAMA_NO_CLOUD="1")
    async with (
        process("ollama", "serve", env=env) as model,
        httpx.AsyncClient(trust_env=False, follow_redirects=False) as client,
    ):
        tags = await ready(client, base + "/api/tags", model, deadline=40)
        if "llama3.2:3b" not in [m["name"] for m in tags.json()["models"]]:
            raise RuntimeError("Required local model missing")
        yield client
