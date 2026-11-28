# Next.js frontend, PRODUCTION build (multi-stage).
#
# Why a production build and not `next dev`?
#  - a broken import or a type error FAILS THE BUILD (`docker compose build`) instead of showing up
#    minutes later in the browser while the dev server compiles page by page;
#  - the container starts in about a second and `docker compose up --wait` can tell when it is ready.
# To hack on the front with hot reload, run it natively (`pnpm dev`): see the README.

FROM node:24-alpine AS base
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1 COPILOTKIT_TELEMETRY_DISABLED=true
RUN npm install --global pnpm@12.17.0

# 1. Dependencies only (cached until package.json or the lockfile change).
FROM base AS deps
COPY package.json pnpm-lock.yaml* pnpm-workspace.yaml* ./
RUN --mount=type=cache,target=/root/.local/share/pnpm/store pnpm install --frozen-lockfile

# 2. Build. `next build` type-checks everything: this is the "does it compile?" gate.
FROM deps AS builder
COPY . .
# Public variables are inlined into the browser bundle at BUILD time.
ARG NEXT_PUBLIC_PRODUCT_NAME="Next.js Django AI Agent Starter"
ARG NEXT_PUBLIC_ASSISTANT_NAME="Starter Assistant"
ENV NEXT_PUBLIC_PRODUCT_NAME=$NEXT_PUBLIC_PRODUCT_NAME NEXT_PUBLIC_ASSISTANT_NAME=$NEXT_PUBLIC_ASSISTANT_NAME
RUN pnpm build

# 3. Optional quality gate: `docker build --target check ./frontend` runs types, lint and tests.
FROM builder AS check
RUN pnpm typecheck && pnpm lint && pnpm test

# 4. Runtime: only what `next start` needs.
FROM base AS runner
ENV NODE_ENV=production
COPY --from=builder /app/package.json ./package.json
COPY --from=builder /app/node_modules ./node_modules
COPY --from=builder /app/.next ./.next
COPY --from=builder /app/public ./public
COPY --from=builder /app/next.config.ts ./next.config.ts
EXPOSE 3000
HEALTHCHECK --interval=10s --timeout=5s --start-period=20s --retries=6 CMD wget -q -O /dev/null http://127.0.0.1:3000/login || exit 1
# Call `next` directly, NOT through `pnpm start`: pnpm re-checks the dependencies before running a
# script and would try to reach the npm registry at runtime (slow, and fails offline).
CMD ["node_modules/.bin/next", "start", "--hostname", "0.0.0.0", "--port", "3000"]
