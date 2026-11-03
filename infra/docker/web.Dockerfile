FROM node:24.22.2-bookworm-slim@sha256:c86ecead9e55a5210ac1727de38a4ca840bf03dcaf34dc9749addbf383b1920c AS build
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

FROM node:24.22.2-bookworm-slim@sha256:c86ecead9e55a5210ac1727de38a4ca840bf03dcaf34dc9749addbf383b1920c AS runtime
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
