#!/bin/sh
# Applies pending Prisma migrations, then starts Next.js.
set -e

echo "[web] Applying database migrations..."
npx prisma migrate deploy

echo "[web] Starting Next.js on :3000 ..."
exec npx next start --port 3000 --hostname 0.0.0.0
