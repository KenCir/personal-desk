FROM node:26.15.0-trixie-slim@sha256:d1bc497dd8ceb2b022365a924f667bca16d1cfe64079911ede70f426a8346818 AS os-base
# User node (UID 1000) already exists. No role manages OS users at runtime.
RUN apt-get -o APT::Update::Error-Mode=any update \
    && DEBIAN_FRONTEND=noninteractive apt-get purge -y --auto-remove passwd \
    && DEBIAN_FRONTEND=noninteractive apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/* /var/cache/apt/archives/*.deb

FROM os-base AS build
WORKDIR /app
COPY . .
RUN npm install --global "$(node -p 'require("./package.json").packageManager')" \
    && pnpm install --frozen-lockfile --strict-peer-dependencies \
    && rm -rf /app/.pnpm-store /root/.local/share/pnpm/store /root/.npm
ENV NEXT_TELEMETRY_DISABLED=1 DATA_SOURCE=mock DESK_STANDALONE=1
RUN cd apps/web && node -e "const r = require('node:module').createRequire(require.resolve('next/package.json')); r('@next/swc-linux-' + process.arch + '-gnu'); r('sharp')"
RUN mkdir -p apps/web/public && pnpm build

FROM os-base AS runtime
RUN rm -rf /usr/local/lib/node_modules/npm /usr/local/bin/npm /usr/local/bin/npx
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0 PORT=3000 DESK_CONTAINER_ROLE=web
COPY --from=build --chown=node:node /app/apps/web/.next/standalone ./
COPY --from=build --chown=node:node /app/apps/web/.next/static ./apps/web/.next/static
COPY --from=build --chown=node:node /app/apps/web/public ./apps/web/public
COPY --chown=node:node scripts/docker/secrets.mjs scripts/docker/preload.mjs ./scripts/docker/
USER node
EXPOSE 3000
CMD ["node", "--import", "./scripts/docker/preload.mjs", "apps/web/server.js"]
