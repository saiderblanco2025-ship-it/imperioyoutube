# syntax=docker/dockerfile:1

# --- Build stage ---
FROM python:3.13-slim AS build
WORKDIR /src

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

RUN --mount=type=bind,source=requirements.txt,target=requirements.txt \
    --mount=type=cache,target=/root/.cache/pip \
    pip install --no-compile -r requirements.txt

COPY src ./src
COPY prompts ./prompts
COPY schemas ./schemas
COPY examples ./examples

# --- Runtime stage ---
FROM python:3.13-slim AS runtime
WORKDIR /app

RUN --mount=type=cache,target=/var/cache/apt,sharing=locked \
    --mount=type=cache,target=/var/lib/apt,sharing=locked \
    apt-get update && \
    apt-get install -y --no-install-recommends ffmpeg fonts-dejavu-core && \
    rm -rf /var/lib/apt/lists/*

RUN addgroup --system --gid 1001 appgroup && \
    adduser --system --uid 1001 --ingroup appgroup appuser && \
    mkdir -p /app/output && \
    chown -R 1001:1001 /app

COPY --from=build --link --chown=1001:1001 /opt/venv /opt/venv
COPY --from=build --link --chown=1001:1001 /src /app

ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONPATH="/app/src" \
    PYTHONUNBUFFERED=1 \
    IMPERIO_ENV_FILE="/app/output/.env"

USER appuser
EXPOSE 8765

LABEL org.opencontainers.image.source="https://github.com/saiderblanco2025-ship-it/imperioyoutube"

ENTRYPOINT ["python", "-u", "-m", "imperio", "ui"]
CMD ["--host", "0.0.0.0", "--port", "8765", "--out", "/app/output"]
