from typing import List, Tuple, Dict, Any

import chromadb
from langchain_core.documents import Document
from sentence_transformers import SentenceTransformer

from src.config.settings import settings
from src.utils.logger import get_logger

logger = get_logger(__name__)


class ChromaVectorStore:
    def __init__(self, collection_name: str = None):
        collection_name = collection_name or settings.collection_name
        self.client = chromadb.PersistentClient(path=settings.chroma_path)
        self.collection = self.client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine"},
        )
        # Embedding model runs fully locally — no API calls
        logger.info(f"Loading embedding model '{settings.embedding_model}'…")
        self._embed_model = SentenceTransformer(settings.embedding_model)
        logger.info(
            f"ChromaDB initialised — collection '{collection_name}' "
            f"({self.collection.count()} chunks)"
        )

    # ------------------------------------------------------------------
    def _embed(self, texts: List[str]) -> List[List[float]]:
        # normalize_embeddings=True gives unit vectors → cosine = dot product
        return self._embed_model.encode(
            texts, normalize_embeddings=True, show_progress_bar=False
        ).tolist()

    # ------------------------------------------------------------------
    def add_documents(self, documents: List[Document], batch_size: int = 100) -> None:
        for batch_start in range(0, len(documents), batch_size):
            batch = documents[batch_start : batch_start + batch_size]
            texts = [d.page_content for d in batch]
            ids = [d.metadata["chunk_id"] for d in batch]
            metadatas = []
            for d in batch:
                meta: Dict[str, Any] = {}
                for k, v in d.metadata.items():
                    if v is None or v == "":
                        meta[k] = ""
                    elif isinstance(v, (str, int, float, bool)):
                        meta[k] = v
                    else:
                        meta[k] = str(v)
                metadatas.append(meta)

            embeddings = self._embed(texts)
            self.collection.upsert(
                ids=ids,
                documents=texts,
                embeddings=embeddings,
                metadatas=metadatas,
            )
            logger.info(
                f"Upserted batch {batch_start // batch_size + 1} "
                f"({len(batch)} chunks) into ChromaDB"
            )

    # ------------------------------------------------------------------
    def query(
        self, query_text: str, top_k: int = 20
    ) -> List[Tuple[str, Dict[str, Any], float]]:
        query_embedding = self._embed([query_text])[0]
        results = self.collection.query(
            query_embeddings=[query_embedding],
            n_results=min(top_k, self.collection.count() or 1),
            include=["documents", "metadatas", "distances"],
        )
        output: List[Tuple[str, Dict[str, Any], float]] = []
        for doc, meta, dist in zip(
            results["documents"][0],
            results["metadatas"][0],
            results["distances"][0],
        ):
            score = 1.0 - dist / 2.0  # cosine distance → similarity
            output.append((doc, meta, score))
        return output

    def get_collection_count(self) -> int:
        return self.collection.count()
