"""Use the real retriever and API with split, deterministic model outputs."""

import json
from pathlib import Path

import uvicorn

import api.main as api
from src.llm.generator import REFUSAL_MESSAGE
from src.retrieval.pipeline import RetrievalPipeline

if Path(".git").exists():
    raise AssertionError("Run in the disposable export")
rows = iter(json.loads(Path("tests/outcomes.json").read_text()))
retrieve = RetrievalPipeline.retrieve


def retrieval(self, query, **kwargs):
    if "library" in query:
        return {"final_chunks": []}
    return retrieve(self, query, **kwargs)


def tokens(*args):
    value = next(rows)[1].replace("{refusal}", REFUSAL_MESSAGE)
    yield value[:23]
    yield value[23:]


RetrievalPipeline.retrieve = retrieval
api.stream_tokens = tokens
uvicorn.run(api.app, host="127.0.0.1", port=19758)
