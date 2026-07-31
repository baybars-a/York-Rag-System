#!/usr/bin/env bash
# Boot the real stack, capture the README demo assets, tear it down.
#
# Everything captured is the actual product answering actual queries. Generation
# on CPU is slow, so LLM_MAX_TOKENS is lowered for the capture — the answer is
# genuine, just shorter than the default cap.
#
# Usage:  bash scripts/run_demo.sh [--keep]      (--keep leaves the servers up)
set -euo pipefail

cd "$(dirname "$0")/.."

API_PORT=${API_PORT:-8000}
WEB_PORT=${WEB_PORT:-3000}
export LLM_MAX_TOKENS=${LLM_MAX_TOKENS:-140}
export ALLOW_UNAUTHENTICATED=${ALLOW_UNAUTHENTICATED:-1}
export RAG_API_URL="http://127.0.0.1:${API_PORT}"

pids=()
cleanup() {
  if [[ "${1:-}" != "keep" ]]; then
    echo "[demo] stopping servers"
    for pid in "${pids[@]:-}"; do kill "$pid" 2>/dev/null || true; done
  fi
}
trap 'cleanup' EXIT

wait_for() { # url, label, tries
  local url=$1 label=$2 tries=${3:-120}
  echo -n "[demo] waiting for ${label} "
  for _ in $(seq 1 "$tries"); do
    if curl -sf -o /dev/null "$url"; then echo "— up"; return 0; fi
    printf "."
    sleep 2
  done
  echo " — TIMEOUT"; return 1
}

echo "[demo] checking Ollama"
curl -sf -o /dev/null "${OLLAMA_HOST:-http://localhost:11434}/api/tags" \
  || { echo "Ollama is not running; start it first."; exit 1; }

echo "[demo] starting RAG API on :${API_PORT}"
python -m uvicorn api.main:app --host 127.0.0.1 --port "${API_PORT}" \
  > /tmp/demo_api.log 2>&1 &
pids+=($!)
# /health is 503 until the index is loaded, so this waits for readiness, not just
# for the socket to open.
wait_for "http://127.0.0.1:${API_PORT}/health" "RAG API index" 180

# A production build, not `next dev`: the dev server races the build output on
# Windows (EPERM renaming .next/**), and a captured demo should show what
# actually ships rather than a dev bundle with an overlay.
echo "[demo] building web"
( cd web && npx next build > /tmp/demo_build.log 2>&1 ) \
  || { echo "web build failed:"; tail -20 /tmp/demo_build.log; exit 1; }

echo "[demo] starting web on :${WEB_PORT}"
( cd web && npx next start --port "${WEB_PORT}" > /tmp/demo_web.log 2>&1 & echo $! > /tmp/demo_web.pid )
pids+=("$(cat /tmp/demo_web.pid)")
wait_for "http://localhost:${WEB_PORT}" "web app" 120

# The capture script lives under web/ because ESM resolves bare imports relative
# to the importing FILE, not the cwd — `playwright` is a devDependency of web/,
# and a script at the repo root could not import it however it was invoked.
echo "[demo] capturing"
( cd web && node scripts/capture_demo.mjs \
    --base "http://localhost:${WEB_PORT}" --out ../docs/img )

# Video -> GIF. Two-pass palette so the text stays legible at 12fps.
if command -v ffmpeg > /dev/null && [ -d .demo-video ]; then
  webm=$(ls -t .demo-video/*.webm 2>/dev/null | head -1 || true)
  if [ -n "$webm" ]; then
    echo "[demo] building GIF from ${webm}"
    ffmpeg -y -loglevel error -i "$webm" \
      -vf "fps=12,scale=900:-1:flags=lanczos,palettegen" /tmp/demo_palette.png
    ffmpeg -y -loglevel error -i "$webm" -i /tmp/demo_palette.png \
      -lavfi "fps=12,scale=900:-1:flags=lanczos[x];[x][1:v]paletteuse" \
      docs/img/demo.gif
    echo "[demo] wrote docs/img/demo.gif ($(du -h docs/img/demo.gif | cut -f1))"
  fi
fi

if [[ "${1:-}" == "--keep" ]]; then
  echo "[demo] servers left running (api :${API_PORT}, web :${WEB_PORT})"
  trap 'cleanup keep' EXIT
fi
echo "[demo] done — assets in docs/img/"
