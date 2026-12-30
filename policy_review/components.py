"""Rebuild the legacy fingerprint using the exact ingredient list and emit only digests."""

import hashlib
import importlib.metadata as packages
import platform
from pathlib import Path

from policy_review.history import require


def code_hashes(dirs):
    return {
        p.as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for d in dirs
        for p in Path(d).rglob("*.py")
    }


def components(rows, index, model, probes):
    from src.config.settings import settings
    from src.evaluation.identity import fingerprint
    from src.ingestion.snapshot import digest

    versions = {
        k: packages.version(k)
        for k in ("transformers", "sentence-transformers", "torch", "bm25s", "chromadb")
    }
    fields = dict(
        rows=rows,
        k=5,
        split=[],
        code=code_hashes(("src", "scripts")),
        packages=versions,
        manifest=index,
        settings=settings.model_dump(exclude={"api_shared_secret"}),
    )
    legacy = fingerprint(rows, 5, [])
    require(digest(list(fields.values())) == legacy, "Fingerprint recipe drift")
    return dict(
        snapshot=index["snapshot"],
        generation=index["generation"],
        legacy_fingerprint=legacy,
        components={k: digest(v) for k, v in fields.items()},
        index={k: digest(v) for k, v in index.items()},
        settings={k: digest(v) for k, v in fields["settings"].items()},
        packages=versions,
        python=platform.python_version(),
        model=model,
        tokenizer_revision=settings.embedding_revision,
        reranker_revision=settings.reranker_revision,
        replay_code=digest(code_hashes(("api", "policy_review"))),
        controls=digest(probes),
        plan=digest(Path("policy_review/PLAN.md").read_text(encoding="utf8")),
        depths=[20, 40],
        k=5,
        split="development only",
    )
