# Bluye dashboard production image.
# Build context = repo root (D:\Bluye). Build:
#   docker build -f dashboard/Dockerfile -t bluye-dashboard .
#
# The browser runs outside Docker, so NEXT_PUBLIC_BLUYE_API must be a URL the
# browser can reach. Local compose defaults to http://localhost:8080.
FROM node:20-bookworm-slim AS deps

WORKDIR /app
COPY dashboard/package.json dashboard/package-lock.json ./
RUN npm ci

FROM node:20-bookworm-slim AS builder

WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY dashboard/ ./

ARG NEXT_PUBLIC_BLUYE_API=http://localhost:8080
ARG NEXT_PUBLIC_STATE_PATH=/api/dashboard/state
ENV NEXT_PUBLIC_BLUYE_API=$NEXT_PUBLIC_BLUYE_API \
    NEXT_PUBLIC_STATE_PATH=$NEXT_PUBLIC_STATE_PATH \
    NEXT_TELEMETRY_DISABLED=1

RUN npm run build
RUN npm prune --omit=dev

FROM node:20-bookworm-slim AS runner

WORKDIR /app
ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    HOSTNAME=0.0.0.0 \
    PORT=3000

COPY --from=builder --chown=node:node /app/package.json ./package.json
COPY --from=builder --chown=node:node /app/package-lock.json ./package-lock.json
COPY --from=builder --chown=node:node /app/next.config.mjs ./next.config.mjs
COPY --from=builder --chown=node:node /app/public ./public
COPY --from=builder --chown=node:node /app/.next ./.next
COPY --from=builder --chown=node:node /app/node_modules ./node_modules

USER node
EXPOSE 3000
HEALTHCHECK --interval=15s --timeout=5s --retries=10 --start-period=30s \
  CMD node -e "fetch('http://127.0.0.1:3000').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))"

CMD ["npm", "run", "start"]
