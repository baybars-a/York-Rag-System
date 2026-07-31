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
# High enough that the answer finishes its last citation — a demo screenshot
# ending in a dangling "[Source" looks like a bug. Still below the 600 default so
# the capture does not take forever on CPU.
export LLM_MAX_TOKENS=${LLM_MAX_TOKENS:-320}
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

# Video -> GIF.
#
# The recording is mostly dead air: generation on CPU takes minutes, so a
# real-time GIF would be ~13 MB of a barely-moving page. It is accelerated
# ${GIF_SPEED}x and capped at ${GIF_MAX_SECONDS}s of output. The README labels it
# as sped up and quotes the real measured latency next to it — an unlabelled
# accelerated demo would misrepresent the system's speed.
GIF_SPEED=${GIF_SPEED:-8}
GIF_MAX_SECONDS=${GIF_MAX_SECONDS:-20}
if command -v ffmpeg > /dev/null && [ -d .demo-video ]; then
  webm=$(ls -t .demo-video/*.webm 2>/dev/null | head -1 || true)
  if [ -n "$webm" ]; then
    echo "[demo] building GIF from ${webm} (${GIF_SPEED}x)"
    filters="setpts=PTS/${GIF_SPEED},fps=10,scale=760:-1:flags=lanczos"
    ffmpeg -y -loglevel error -i "$webm" \
      -vf "${filters},palettegen=max_colors=128:stats_mode=diff" /tmp/demo_palette.png
    ffmpeg -y -loglevel error -i "$webm" -i /tmp/demo_palette.png \
      -lavfi "${filters}[x];[x][1:v]paletteuse=dither=bayer:bayer_scale=3" \
      -t "${GIF_MAX_SECONDS}" docs/img/demo.gif
    echo "[demo] wrote docs/img/demo.gif ($(du -h docs/img/demo.gif | cut -f1))"
  fi
fi

if [[ "${1:-}" == "--keep" ]]; then
  echo "[demo] servers left running (api :${API_PORT}, web :${WEB_PORT})"
  trap 'cleanup keep' EXIT
fi
echo "[demo] done — assets in docs/img/"
