# ── Stage 1: Dependencies ───────────────────────────────────────────────────
FROM node:20-slim AS deps

WORKDIR /app

# `npm ci` installs exactly what package-lock.json pins — an install here can
# never silently pick up a newer transitive dependency than the one tested.
COPY package.json package-lock.json ./
RUN npm ci

# ── Stage 2: Builder ────────────────────────────────────────────────────────
FROM node:20-slim AS builder

WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1

COPY --from=deps /app/node_modules ./node_modules
COPY . .

# Prisma client is generated from the schema at build time.
RUN npx prisma generate && npm run build

# ── Stage 3: Runtime ────────────────────────────────────────────────────────
FROM node:20-slim AS runtime

WORKDIR /app
ENV NODE_ENV=production
ENV NEXT_TELEMETRY_DISABLED=1

# node:20-slim ships a `node` user; use it rather than running as root.
RUN mkdir -p /data && chown -R node:node /data

COPY --from=builder --chown=node:node /app/node_modules ./node_modules
COPY --from=builder --chown=node:node /app/.next ./.next
COPY --from=builder --chown=node:node /app/public ./public
COPY --from=builder --chown=node:node /app/package.json ./package.json
COPY --from=builder --chown=node:node /app/prisma ./prisma
COPY --from=builder --chown=node:node /app/lib/generated ./lib/generated
COPY --from=builder --chown=node:node /app/docker-entrypoint.sh ./docker-entrypoint.sh
RUN chmod +x docker-entrypoint.sh

USER node

EXPOSE 3000

ENTRYPOINT ["./docker-entrypoint.sh"]
