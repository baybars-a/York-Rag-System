"""Bounded local Ollama preflight for container initialization."""

import sys

import httpx

from src.config.settings import settings


def main(pull: bool = False) -> None:
    model = settings.llm_model
    with httpx.Client(base_url=settings.ollama_host, timeout=10) as client:

        def ready():
            tags = client.get("/api/tags").raise_for_status().json()
            return any(row["name"] == model for row in tags["models"])

        if ready():
            return
        if pull:
            result = client.post("/api/pull", json={"model": model, "stream": False}, timeout=900)
            if result.raise_for_status().json().get("status") == "success" and ready():
                return
        raise RuntimeError(f"Missing required local model {model}")


if __name__ == "__main__":
    main("--pull" in sys.argv)
