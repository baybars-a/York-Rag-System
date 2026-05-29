#!/bin/sh
# docker-entrypoint.sh — waits for Ollama, pulls the model, then starts Streamlit.
set -e

OLLAMA_HOST="${OLLAMA_HOST:-http://localhost:11434}"
MODEL="${LLM_MODEL:-llama3.2:3b}"

echo "[startup] Waiting for Ollama at ${OLLAMA_HOST} ..."
until curl -sf "${OLLAMA_HOST}/api/tags" > /dev/null 2>&1; do
    printf "."
    sleep 3
done
echo ""
echo "[startup] Ollama is ready."

echo "[startup] Ensuring model '${MODEL}' is available (pulls once, cached in volume)..."
curl -s "${OLLAMA_HOST}/api/pull" \
    -H "Content-Type: application/json" \
    -d "{\"name\": \"${MODEL}\"}" \
    --no-buffer | grep -E '"status"|"error"' | tail -5
echo ""
echo "[startup] Model ready."

echo "[startup] Starting Streamlit..."
exec streamlit run app/streamlit_app.py \
    --server.address=0.0.0.0 \
    --server.port=8501 \
    --server.headless=true
