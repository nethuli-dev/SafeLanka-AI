# syntax=docker/dockerfile:1
#
# Production image of the SafeLanka AI backend. Build it from the backend folder:
#
#   docker build --platform linux/amd64 -t safelanka-backend .
#
# requirements-render.txt is locked for Linux x86-64, so build for linux/amd64.
#
# The image holds no settings that differ between hosts and no secrets. Pass them
# when the container starts, never with ARG or ENV here: CORS_ORIGINS, QDRANT_URL,
# QDRANT_API_KEY, GEMINI_API_KEY, GEMINI_MODEL (see backend/.env.example).
# The server refuses to start without CORS_ORIGINS and QDRANT_URL.

# The same Python as .python-version, pinned by digest. Change all three together.
FROM python:3.12.16-slim-trixie@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76 AS base


# --- Build: packages and the embedding model ------------------------------------
FROM base AS build
WORKDIR /srv/backend

RUN python -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH

COPY requirements-render.txt ./
RUN pip install --no-cache-dir --require-hashes -r requirements-render.txt

# Only the files this step needs, so that other code changes do not download the
# model again. It checks Python and the CPU-only PyTorch, downloads the pinned
# model revision into .model/, and proves that the app's own code can load it.
COPY app/__init__.py app/
COPY app/services/__init__.py app/services/embedding_service.py app/services/
COPY scripts/prepare_production.py scripts/
RUN python -m scripts.prepare_production


# --- Runtime ----------------------------------------------------------------------
FROM base AS runtime
WORKDIR /srv/backend

RUN useradd --system --no-create-home --shell /usr/sbin/nologin safelanka

COPY --from=build /opt/venv /opt/venv
COPY --from=build /srv/backend/.model .model
COPY app app

# PUBLIC_DEPLOYMENT: uploads (no sign-in yet) and the Gemini test route stay off
# unless someone changes this on purpose.
# HF_HUB_OFFLINE: the model is in the image, so nothing is downloaded at run time.
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    HF_HUB_OFFLINE=1 \
    HF_HUB_DISABLE_TELEMETRY=1 \
    PUBLIC_DEPLOYMENT=true \
    PORT=8000

# The files belong to root, so the server cannot change its own code or model.
USER safelanka
EXPOSE 8000

# "exec" lets the server receive the host's stop signal and shut down cleanly.
# One worker: the rate limiter counts in memory. See the root README for the flags.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port \"$PORT\" --workers 1 --no-proxy-headers"]
