"""Stage immutable search generations. The only publication point is active.json."""

import hashlib
import json
import os
import re
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from src.config.settings import settings
from src.ingestion.document_loader import MAX_FILE_SIZE, load_documents

SCHEMA = "span-v2"


def digest(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def root() -> Path:
    return Path(settings.index_root)


def spec() -> dict:
    return {
        "format": SCHEMA,
        "size": settings.chunk_size,
        "overlap": settings.chunk_overlap,
        "model": settings.embedding_model,
        "revision": settings.embedding_revision,
        "collection": settings.collection_name,
        "max": settings.embedding_max_seq_length,
    }


def current() -> dict:
    manifest = json.loads((root() / "active.json").read_text(encoding="utf8"))
    if manifest["config"] != spec() or not re.fullmatch("[0-9a-f]{32}", manifest["generation"]):
        raise ValueError("Incompatible index. Rebuild required")
    if manifest["snapshot"] != digest([spec(), manifest["sources"], manifest["provenance"]]):
        raise ValueError("Index manifest is inconsistent")
    return manifest


def directory(manifest: dict) -> Path:
    return root() / manifest["generation"]


def records(manifest: dict) -> dict:
    path = directory(manifest) / "bm25" / "documents.json"
    if digest_files(path.parent) != manifest["lexical"]:
        raise ValueError("Damaged BM25 files")
    return json.loads(path.read_text(encoding="utf8"))


def inventory(path: Path) -> dict[str, str]:
    if not path.is_dir():
        raise ValueError("Missing corpus directory")
    result = {}

    def fail(error):
        raise error

    for parent, dirs, files in os.walk(path, onerror=fail):
        for name in dirs + files:
            file = Path(parent) / name
            if file.is_symlink() or getattr(file, "is_junction", lambda: False)():
                raise ValueError("Links are not allowed in the corpus")
            if name not in files or file.suffix.lower() not in {".txt", ".pdf", ".md"}:
                continue
            if file.stat().st_size > MAX_FILE_SIZE:
                raise ValueError("Oversized source")
            data = file.read_bytes()
            if file.suffix.lower() != ".pdf":
                data.decode("utf8")
            result[file.relative_to(path).as_posix()] = hashlib.sha256(data).hexdigest()
    if not result:
        raise ValueError("Empty corpus")
    return result


def digest_files(path: Path) -> str:
    return digest(
        {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in path.iterdir() if f.is_file()}
    )


def provenance(path: Path) -> dict[str, str]:
    log = path.parent / "scrape_log.json"
    if not log.exists():
        return {}
    urls = {}
    for entry in json.loads(log.read_text(encoding="utf8")):
        url = entry.get("url", "")
        parsed = urlsplit(url)
        if (
            entry.get("status") == "ok"
            and parsed.scheme == "https"
            and parsed.netloc in {"www.yorku.ca", "yorku.ca"}
        ):
            urls[entry["filename"]] = url
    return urls


def validate(manifest: dict, bm: Any, vector: Any) -> None:
    if not bm.is_ready or not bm.documents:
        raise ValueError("Missing BM25 generation")
    expected = {}
    for text, meta in zip(bm.documents, bm.metadatas, strict=True):
        if (
            meta["snapshot"] != manifest["snapshot"]
            or meta["revision"] != manifest["sources"][meta["source_id"]]
        ):
            raise ValueError("Stale provenance")
        expected[meta["chunk_id"]] = (text, {k: v for k, v in meta.items() if v not in ("", None)})
    values = vector.collection.get(include=["documents", "metadatas"])
    actual = {
        i: (t, m)
        for i, t, m in zip(values["ids"], values["documents"], values["metadatas"], strict=True)
    }
    if (
        len(expected) != len(bm.documents)
        or len(expected) != manifest["count"]
        or actual != expected
        or digest_files(Path(bm.index_path)) != manifest["lexical"]
    ):
        raise ValueError("BM25 and Chroma disagree")


def open_pair(manifest: dict):
    from src.bm25.bm25_index import BM25Index
    from src.vectorstore.chroma_store import ChromaVectorStore

    base = directory(manifest)
    bm = BM25Index(str(base / "bm25"))
    if not bm.load() or not (base / "vector" / "chroma.sqlite3").is_file():
        raise ValueError("Incomplete search generation")
    vector = ChromaVectorStore(path=str(base / "vector"), existing=True)
    validate(manifest, bm, vector)
    return bm, vector


def activate(manifest: dict) -> None:
    path = root() / (uuid.uuid4().hex + ".tmp")
    with path.open("x", encoding="utf8") as f:
        json.dump(manifest, f, sort_keys=True)
        f.flush()
        os.fsync(f.fileno())
    os.replace(path, root() / "active.json")


def rollback(generation: str) -> dict:
    if not re.fullmatch("[0-9a-f]{32}", generation):
        raise ValueError("Expected a generation id")
    manifest = json.loads((root() / generation / "manifest.json").read_text(encoding="utf8"))
    if manifest["config"] != spec() or manifest["generation"] != generation:
        raise ValueError("Incompatible rollback target")
    open_pair(manifest)
    activate(manifest)
    return manifest


def publish(path: Path, allow_delete: tuple[str, ...] = (), force: bool = False) -> dict:
    from src.bm25.bm25_index import BM25Index
    from src.chunking.chunker import chunk_documents
    from src.vectorstore.chroma_store import ChromaVectorStore

    sources = inventory(path)
    urls = provenance(path)
    snapshot = digest([spec(), sources, urls])
    pointer = root() / "active.json"
    original = pointer.read_bytes() if pointer.exists() else None
    if original:
        old = json.loads(original)
        missing = old["sources"].keys() - sources.keys()
        if missing - set(allow_delete):
            raise ValueError(
                f"Confirm removed files individually with --allow-delete: {sorted(missing)}"
            )
        if old["snapshot"] == snapshot and not force:
            open_pair(current())
            return old
    docs = load_documents(str(path))
    pages: dict[str, set[int]] = {}
    for doc in docs:
        meta = doc.metadata
        key = Path(meta["file_path"]).relative_to(path).as_posix()
        meta.update(source_id=key, file_path=key, revision=sources[key], snapshot=snapshot)
        if meta["file_type"] == "pdf":
            pages.setdefault(key, set()).add(meta["page_number"])
            continue
        title = re.search(r"^Title: (.+)$", doc.page_content, re.M)
        if title:
            meta["title"] = title[1].strip()
        if key in urls and f"Source: {urls[key]}" in doc.page_content.splitlines()[:8]:
            meta["url"] = urls[key]
    for doc in docs:
        m = doc.metadata
        if m["file_type"] == "pdf" and len(pages[m["source_id"]]) != m["total_pages"]:
            raise ValueError("Incomplete PDF. Inspect missing or scanned pages before indexing")
    chunks = chunk_documents(docs)
    if {c.metadata["source_id"] for c in chunks} != sources.keys():
        raise ValueError("Unreadable or empty inputs. Retaining active generation")
    generation = uuid.uuid4().hex
    base = root() / generation
    base.mkdir(parents=True)
    bm = BM25Index(str(base / "bm25"))
    bm.build(chunks)
    vector = ChromaVectorStore(path=str(base / "vector"))
    vector.add_documents(chunks)
    manifest = {
        "snapshot": snapshot,
        "config": spec(),
        "generation": generation,
        "sources": sources,
        "provenance": urls,
        "count": len(chunks),
        "lexical": digest_files(base / "bm25"),
    }
    validate(manifest, bm, vector)
    if inventory(path) != sources or provenance(path) != urls:
        raise ValueError("Corpus changed during build")
    if (pointer.read_bytes() if pointer.exists() else None) != original:
        raise ValueError("Another generation was published")
    (base / "manifest.json").write_text(json.dumps(manifest), encoding="utf8")
    activate(manifest)
    return manifest
