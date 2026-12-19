FROM node:26.15.0-trixie-slim@sha256:d1bc497dd8ceb2b022365a924f667bca16d1cfe64079911ede70f426a8346818 AS os-base
# User node (UID 1000) already exists. No role manages OS users at runtime.
RUN apt-get -o APT::Update::Error-Mode=any update \
    && DEBIAN_FRONTEND=noninteractive apt-get purge -y --auto-remove passwd \
    && DEBIAN_FRONTEND=noninteractive apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/* /var/cache/apt/archives/*.deb

FROM os-base AS maintenance-dependencies
WORKDIR /app
COPY . .
RUN npm install --global "$(node -p 'require("./package.json").packageManager')" \
    && pnpm --filter @personal-desk/database... install --frozen-lockfile --strict-peer-dependencies \
    && pnpm --filter @personal-desk/database deploy --legacy /database \
    && rm -rf /app/node_modules /app/.pnpm-store /root/.local/share/pnpm/store /root/.npm

# Explicitly invoked one-off operations only. No scheduled Worker command here.
FROM os-base AS maintenance
WORKDIR /app
RUN rm -rf /usr/local/lib/node_modules/npm /usr/local/bin/npm /usr/local/bin/npx
COPY --from=maintenance-dependencies /database ./packages/database
COPY tsconfig.base.json ./
COPY scripts/docker/secrets.mjs scripts/docker/preload.mjs scripts/docker/maintenance.mjs ./scripts/docker/
ENV NODE_ENV=production DESK_CONTAINER_ROLE=maintenance
USER node
ENTRYPOINT ["node", "--import", "./scripts/docker/preload.mjs", "scripts/docker/maintenance.mjs"]

FROM os-base AS production-dependencies
WORKDIR /app
COPY . .
RUN npm install --global "$(node -p 'require("./package.json").packageManager')" \
    && pnpm --filter @personal-desk/worker... install --prod --frozen-lockfile --strict-peer-dependencies \
    && rm -rf /app/.pnpm-store /root/.local/share/pnpm/store /root/.npm

FROM os-base AS runtime
RUN rm -rf /usr/local/lib/node_modules/npm /usr/local/bin/npm /usr/local/bin/npx
WORKDIR /app/apps/worker
COPY --from=production-dependencies --chown=node:node /app /app
ENV NODE_ENV=production DESK_CONTAINER_ROLE=worker WORKER_HEARTBEAT_FILE=/tmp/worker-heartbeat.json
USER node
ENTRYPOINT ["node", "--import", "/app/scripts/docker/preload.mjs", "--import", "tsx", "src/main.ts"]
