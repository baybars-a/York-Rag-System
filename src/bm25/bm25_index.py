"""BM25 retrieval backed by a persisted inverted index.

Previously this used `rank_bm25`, which (a) has no on-disk index format, so every
boot re-tokenised the whole corpus, and (b) scores by building a dense array over
all N documents per query. `bm25s` persists the postings and retrieves via the
inverted index, so boot is a memory-map and query cost scales with the number of
query terms rather than the corpus size.
"""
from __future__ import annotations

import json
import os
from typing import Any

import bm25s

from src.config.settings import settings
from src.retrieval.chunk import Chunk
from src.retrieval.scored import ScoredChunk, ScoreType
from src.utils.logger import get_logger

logger = get_logger(__name__)

_DOCS_FILE = "documents.json"


class BM25Index:
    def __init__(self, index_path: str | None = None) -> None:
        self.index: bm25s.BM25 | None = None
        self.documents: list[str] = []
        self.metadatas: list[dict[str, Any]] = []
        self.index_path: str = index_path or settings.bm25_index_path

    # ------------------------------------------------------------------
    @property
    def is_ready(self) -> bool:
        return self.index is not None

    # ------------------------------------------------------------------
    def build(self, documents: list[Chunk]) -> None:
        self.documents = [d.page_content for d in documents]
        self.metadatas = [d.metadata for d in documents]

        corpus_tokens = bm25s.tokenize(self.documents, show_progress=False)
        self.index = bm25s.BM25()
        self.index.index(corpus_tokens, show_progress=False)
        logger.info(f"BM25 index built with {len(self.documents)} documents")
        self.save()

    # ------------------------------------------------------------------
    def save(self) -> None:
        if self.index is None:
            raise RuntimeError("Nothing to save — build the index first.")
        os.makedirs(self.index_path, exist_ok=True)
        # `corpus=None`: the texts live alongside their metadata in documents.json
        # so the two can never drift out of sync.
        self.index.save(self.index_path, corpus=None)
        with open(
            os.path.join(self.index_path, _DOCS_FILE), "w", encoding="utf-8"
        ) as f:
            json.dump(
                {"documents": self.documents, "metadatas": self.metadatas},
                f,
                ensure_ascii=False,
            )
        logger.info(f"BM25 index saved → {self.index_path}")

    # ------------------------------------------------------------------
    def load(self) -> bool:
        """Load the pre-built index. No re-tokenisation of the corpus."""
        docs_file = os.path.join(self.index_path, _DOCS_FILE)
        if not os.path.isdir(self.index_path) or not os.path.exists(docs_file):
            return False
        try:
            self.index = bm25s.BM25.load(self.index_path, load_corpus=False)
            with open(docs_file, encoding="utf-8") as f:
                data = json.load(f)
            self.documents = data["documents"]
            self.metadatas = data["metadatas"]
        except Exception as exc:
            logger.exception(f"Failed to load BM25 index from {self.index_path}: {exc}")
            self.index = None
            return False
        logger.info(
            f"BM25 index loaded ← {self.index_path} ({len(self.documents)} docs)"
        )
        return True

    # ------------------------------------------------------------------
    def query(self, query: str, top_k: int = 20) -> list[ScoredChunk]:
        """Top-k documents, scores normalised to [0, 1] by the query's own max.

        Normalisation makes scores comparable within a query (which is all RRF
        and the UI need); they are NOT comparable across queries.
        """
        if self.index is None:
            raise RuntimeError("BM25 index not built or loaded. Run ingestion first.")
        if not self.documents:
            return []

        k = min(top_k, len(self.documents))
        query_tokens = bm25s.tokenize(query, show_progress=False)
        indices, scores = self.index.retrieve(
            query_tokens, k=k, show_progress=False
        )

        row_scores = [float(s) for s in scores[0]]
        max_score = max(row_scores) if row_scores else 0.0
        if max_score <= 0:
            max_score = 1.0

        return [
            ScoredChunk(
                text=self.documents[int(idx)],
                metadata=self.metadatas[int(idx)],
                score=score / max_score,
                score_type=ScoreType.BM25,
            )
            for idx, score in zip(indices[0], row_scores, strict=True)
        ]
