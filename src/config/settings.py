from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # ── Local LLM via Ollama ─────────────────────────────────────────────
    llm_model: str = "llama3.2:3b"
    ollama_host: str = "http://localhost:11434"

    # ── Local embeddings via SentenceTransformers ────────────────────────
    # Model is downloaded once (~90 MB) and cached in the Docker image.
    embedding_model: str = "all-MiniLM-L6-v2"

    # ── Storage ──────────────────────────────────────────────────────────
    chroma_path: str = "./data/chroma_db"
    bm25_index_path: str = "./data/bm25_index/bm25.pkl"
    docs_path: str = "./data/documents"
    collection_name: str = "university_policies"

    # ── Chunking ─────────────────────────────────────────────────────────
    chunk_size: int = 1000
    chunk_overlap: int = 150

    # ── Retrieval ────────────────────────────────────────────────────────
    top_k_retrieve: int = 20
    top_k_rerank: int = 6
    rrf_k: int = 60
    confidence_threshold: float = 0.3

    # ── Misc ─────────────────────────────────────────────────────────────
    log_level: str = "INFO"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"


settings = Settings()
