FROM python:3.14.10-slim-bookworm@sha256:516b51cb9db2ef061e465c803e50f64361b82cefd91e525b889b967b83e83527 AS certificates
FROM node:24.22.2-bookworm-slim@sha256:c86ecead9e55a5210ac1727de38a4ca840bf03dcaf34dc9749addbf383b1920c AS node-base
COPY --from=certificates /etc/ssl/certs/ca-certificates.crt /etc/ssl/certs/ca-certificates.crt
# CVE-2026-109518: bootstrap over HTTPS and pin the Debian security update.
RUN sed -i 's|http://deb.debian.org|https://deb.debian.org|g' /etc/apt/sources.list.d/debian.sources \
    && apt-get update --error-on=any \
    && apt-get install --yes --no-install-recommends --only-upgrade apt=2.6.2 libapt-pkg6.0=2.6.2 \
    && rm -rf /var/lib/apt/lists/*

FROM node-base AS build
RUN npm install --global --ignore-scripts pnpm@11.28.10
WORKDIR /opt/finsight
ENV NEXT_TELEMETRY_DISABLED=1
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
COPY patches patches
COPY apps/web/package.json apps/web/package.json
COPY packages/contracts/package.json packages/contracts/package.json
RUN --mount=type=cache,target=/pnpm/store,sharing=locked pnpm install --frozen-lockfile --store-dir=/pnpm/store
COPY apps/web apps/web
COPY packages/contracts packages/contracts
RUN pnpm --filter @finsight/contracts build && pnpm --filter @finsight/web build

FROM node-base AS runtime
# Standalone Next needs node only; remove unused package managers and their vendored code.
RUN rm -rf /usr/local/lib/node_modules/npm /usr/local/lib/node_modules/corepack \
    && rm -f /usr/local/bin/npm /usr/local/bin/npx /usr/local/bin/corepack /usr/local/bin/pnpm /usr/local/bin/pnpx
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0 PORT=3000
WORKDIR /opt/finsight
COPY --from=build --chown=node:node /opt/finsight/apps/web/.next/standalone ./
COPY --from=build --chown=node:node /opt/finsight/apps/web/.next/static ./apps/web/.next/static
USER node
WORKDIR /opt/finsight/apps/web
CMD ["node", "server.js"]
