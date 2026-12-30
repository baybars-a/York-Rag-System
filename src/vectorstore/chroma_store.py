from __future__ import annotations

import time
from typing import Any

import chromadb
from sentence_transformers import SentenceTransformer

from src.config.settings import settings
from src.retrieval.chunk import Chunk
from src.retrieval.scored import ScoredChunk, ScoreType
from src.utils.logger import get_logger

logger = get_logger(__name__)

_COUNT_TTL_SECONDS = 60.0


class ChromaVectorStore:
    def __init__(
        self, collection_name: str | None = None, *, path: str | None = None, existing: bool = False
    ) -> None:
        collection_name = collection_name or settings.collection_name
        self.client = chromadb.PersistentClient(path=path or settings.chroma_path)
        self.collection = (
            self.client.get_collection(name=collection_name)
            if existing
            else self.client.get_or_create_collection(
                name=collection_name,
                metadata={"hnsw:space": "cosine"},
            )
        )
        # Embedding model runs fully locally — no API calls
        logger.info(f"Loading embedding model '{settings.embedding_model}'…")
        self._embed_model = SentenceTransformer(
            settings.embedding_model, revision=settings.embedding_revision
        )
        self._cached_count: int | None = None
        self._count_fetched_at: float = 0.0
        logger.info(
            f"ChromaDB initialised — collection '{collection_name}' "
            f"({self.get_collection_count()} chunks)"
        )

    # ------------------------------------------------------------------
    def _embed(self, texts: list[str]) -> list[list[float]]:
        # normalize_embeddings=True gives unit vectors → cosine = dot product
        return self._embed_model.encode(
            texts, normalize_embeddings=True, show_progress_bar=False
        ).tolist()

    # ------------------------------------------------------------------
    def add_documents(self, documents: list[Chunk], batch_size: int = 100) -> None:
        for batch_start in range(0, len(documents), batch_size):
            batch = documents[batch_start : batch_start + batch_size]
            texts = [d.page_content for d in batch]
            ids = [d.metadata["chunk_id"] for d in batch]
            metadatas = []
            for d in batch:
                meta: dict[str, Any] = {}
                for k, v in d.metadata.items():
                    # Chroma rejects None; drop the key entirely so consumers can
                    # distinguish "absent" from the empty string (see M2/page_number).
                    if v is None or v == "":
                        continue
                    if isinstance(v, str | int | float | bool):
                        meta[k] = v
                    else:
                        meta[k] = str(v)
                metadatas.append(meta)

            embeddings = self._embed(texts)
            self.collection.upsert(
                ids=ids,
                documents=texts,
                embeddings=embeddings,  # type: ignore[arg-type]
                metadatas=metadatas,  # type: ignore[arg-type]
            )
            logger.info(
                f"Upserted batch {batch_start // batch_size + 1} "
                f"({len(batch)} chunks) into ChromaDB"
            )
        self._cached_count = None  # invalidate

    # ------------------------------------------------------------------
    def query(self, query_text: str, top_k: int = 20) -> list[ScoredChunk]:
        count = self.get_collection_count()
        if count == 0:
            return []
        query_embedding = self._embed([query_text])[0]
        results = self.collection.query(
            query_embeddings=[query_embedding],  # type: ignore[arg-type]
            n_results=min(top_k, count),
            include=["documents", "metadatas", "distances"],
        )
        # Each of these is Optional in Chroma's return type: a field the caller
        # did not `include` comes back as None rather than being absent.
        docs = results.get("documents") or []
        metas = results.get("metadatas") or []
        dists = results.get("distances") or []
        if not docs or not metas or not dists:
            return []

        output: list[ScoredChunk] = []
        for doc, meta, dist in zip(docs[0], metas[0], dists[0], strict=True):
            # Chroma's cosine distance is 1 - cos(a, b), so this is the true
            # cosine similarity in [-1, 1] — not a rescaling of it.
            score = 1.0 - float(dist)
            output.append(
                ScoredChunk(
                    text=doc,
                    metadata=dict(meta),
                    score=score,
                    score_type=ScoreType.COSINE,
                )
            )
        return output

    # ------------------------------------------------------------------
    def get_collection_count(self) -> int:
        """Chunk count, cached briefly — it was being queried on every search."""
        now = time.monotonic()
        if self._cached_count is None or now - self._count_fetched_at > _COUNT_TTL_SECONDS:
            self._cached_count = self.collection.count()
            self._count_fetched_at = now
        return self._cached_count
