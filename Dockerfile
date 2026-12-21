# Stage 1: build the React front end
FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# Stage 2: Python API serving the built front end
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.5 /uv /usr/local/bin/uv
WORKDIR /app/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY backend/ ./
RUN uv sync --frozen --no-dev
COPY --from=web /web/dist /app/frontend/dist
ENV CRYOROUTE_FRONTEND_DIST=/app/frontend/dist CRYOROUTE_RESULTS_DIR=/app/backend/results PATH="/app/backend/.venv/bin:$PATH"
EXPOSE 8513
HEALTHCHECK CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8513/cryoroute/api/health')"
CMD ["uvicorn", "cryoroute.api.app:app", "--host", "0.0.0.0", "--port", "8513"]
