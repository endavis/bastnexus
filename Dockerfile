# The web UI is static files, so it is built once whatever the target platform.
FROM --platform=$BUILDPLATFORM node:26-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

FROM python:3.15-slim AS server
COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /bin/
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --extra server --no-install-project
# The build has no Git history to read the version from.
ARG VERSION=0.0.0
ENV SETUPTOOLS_SCM_PRETEND_VERSION=$VERSION
COPY README.md LICENSE ./
COPY src/ src/
RUN uv sync --locked --no-dev --extra server --no-editable

FROM python:3.15-slim
LABEL org.opencontainers.image.source="https://github.com/endavis/bastnexus" \
      org.opencontainers.image.description="A self-hosted game library that launches your games" \
      org.opencontainers.image.licenses="AGPL-3.0-or-later"
RUN useradd --uid 1000 --no-create-home bastnexus
COPY --from=server /app/.venv /app/.venv
COPY --from=web /web/dist /app/web
COPY LICENSE /app/
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1 BASTNEXUS_WEB_DIR=/app/web
USER 1000
EXPOSE 8000
HEALTHCHECK --interval=30s --start-period=30s --start-interval=2s CMD \
    ["python", "-c", "import urllib.request as r; r.urlopen('http://127.0.0.1:8000/api/v1/health/ready', timeout=8)"]
CMD ["bastnexus", "server", "--host", "0.0.0.0", "--port", "8000"]
