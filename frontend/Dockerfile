FROM oven/bun:1-debian AS base

WORKDIR /workspace/frontend

FROM base AS dev

CMD ["bash"]

FROM base AS build

COPY frontend/package.json frontend/bun.lock ./
RUN bun install --frozen-lockfile

COPY frontend /workspace/frontend
ARG VITE_API_BASE_URL=
ENV VITE_API_BASE_URL=${VITE_API_BASE_URL}
RUN bun run build

FROM caddy:2-alpine AS prod

COPY frontend/Caddyfile /etc/caddy/Caddyfile
COPY --from=build /workspace/frontend/dist /srv
