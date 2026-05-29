# ── Stage 1: Builder ────────────────────────────────────────────────────────
FROM python:3.11-slim AS builder

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir --user -r requirements.txt

# Pre-download HuggingFace models into the image so containers start instantly.
# all-MiniLM-L6-v2  (~90 MB)  — embedding model
# ms-marco-MiniLM-L-6-v2 (~117 MB) — cross-encoder reranker
RUN python -c "\
from sentence_transformers import SentenceTransformer, CrossEncoder; \
SentenceTransformer('all-MiniLM-L6-v2'); \
CrossEncoder('cross-encoder/ms-marco-MiniLM-L-6-v2'); \
print('Models cached.')"

# ── Stage 2: Runtime ────────────────────────────────────────────────────────
FROM python:3.11-slim AS runtime

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Python packages
COPY --from=builder /root/.local /root/.local
# HuggingFace model cache (so no download at runtime)
COPY --from=builder /root/.cache/huggingface /root/.cache/huggingface

ENV PATH=/root/.local/bin:$PATH
ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app

# Application code
COPY src/       ./src/
COPY app/       ./app/
COPY scripts/   ./scripts/
COPY docker-entrypoint.sh ./docker-entrypoint.sh
RUN chmod +x docker-entrypoint.sh

# Persistent data directories (overridden by volumes in compose)
RUN mkdir -p data/documents data/chroma_db data/bm25_index

EXPOSE 8501

ENTRYPOINT ["./docker-entrypoint.sh"]
