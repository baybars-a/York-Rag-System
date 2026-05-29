import os
import pickle
import re
from typing import List, Tuple, Dict, Any

from rank_bm25 import BM25Okapi
from langchain_core.documents import Document

from src.config.settings import settings
from src.utils.logger import get_logger

logger = get_logger(__name__)


def _tokenize(text: str) -> List[str]:
    return re.findall(r"\b\w+\b", text.lower())


class BM25Index:
    def __init__(self):
        self.bm25: BM25Okapi | None = None
        self.documents: List[str] = []
        self.metadatas: List[Dict[str, Any]] = []
        self.index_path: str = settings.bm25_index_path

    # ------------------------------------------------------------------
    def build(self, documents: List[Document]) -> None:
        self.documents = [d.page_content for d in documents]
        self.metadatas = [d.metadata for d in documents]
        tokenized = [_tokenize(doc) for doc in self.documents]
        self.bm25 = BM25Okapi(tokenized)
        logger.info(f"BM25 index built with {len(self.documents)} documents")
        self.save()

    # ------------------------------------------------------------------
    def save(self) -> None:
        os.makedirs(os.path.dirname(self.index_path), exist_ok=True)
        with open(self.index_path, "wb") as f:
            pickle.dump(
                {"bm25": self.bm25, "documents": self.documents, "metadatas": self.metadatas},
                f,
            )
        logger.info(f"BM25 index saved → {self.index_path}")

    # ------------------------------------------------------------------
    def load(self) -> bool:
        if not os.path.exists(self.index_path):
            return False
        with open(self.index_path, "rb") as f:
            data = pickle.load(f)
        self.bm25 = data["bm25"]
        self.documents = data["documents"]
        self.metadatas = data["metadatas"]
        logger.info(f"BM25 index loaded ← {self.index_path} ({len(self.documents)} docs)")
        return True

    # ------------------------------------------------------------------
    def query(self, query: str, top_k: int = 20) -> List[Tuple[str, Dict[str, Any], float]]:
        if self.bm25 is None:
            raise RuntimeError("BM25 index not built or loaded. Run ingestion first.")
        tokenized_query = _tokenize(query)
        raw_scores = self.bm25.get_scores(tokenized_query)
        max_score = float(max(raw_scores)) if max(raw_scores) > 0 else 1.0
        top_indices = sorted(range(len(raw_scores)), key=lambda i: raw_scores[i], reverse=True)[
            :top_k
        ]
        return [
            (self.documents[i], self.metadatas[i], float(raw_scores[i]) / max_score)
            for i in top_indices
        ]
