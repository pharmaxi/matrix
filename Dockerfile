# PharmaIntel Dockerfile
# Multi-stage build for optimized production image
# Build: docker build --build-arg PYTHON_VERSION=3.11 -t pharmaintel:prod .

ARG PYTHON_VERSION=3.11

# Stage 1: Builder - Install dependencies
FROM python:${PYTHON_VERSION}-slim as builder

WORKDIR /app

ARG PIP_INDEX_URL=https://pypi.org/simple
ARG PIP_TRUSTED_HOST=pypi.org

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

RUN pip install --no-cache-dir --upgrade pip setuptools wheel && \
    pip install --no-cache-dir --index-url ${PIP_INDEX_URL} \
    --trusted-host ${PIP_TRUSTED_HOST} -r requirements.txt

# Stage 2: Runtime - Production image
FROM python:${PYTHON_VERSION}-slim as runtime

WORKDIR /app

ARG APP_USER=pharmaintel
ARG APP_UID=1000
ARG APP_GID=1000

LABEL maintainer="PharmaIntel Team"
LABEL version="2.5.0"
LABEL description="PharmaIntel - Generic Drug Intelligence Platform"
LABEL org.opencontainers.image.source="https://github.com/pharmaintel/pharmaintel"
LABEL org.opencontainers.image.description="Production image for PharmaIntel"
LABEL org.opencontainers.image.licenses="MIT"

RUN apt-get update && apt-get install -y --no-install-recommends \
    libnss3 \
    libnspr4 \
    libatk1.0-0 \
    libatk-bridge2.0-0 \
    libcups2 \
    libdrm2 \
    libxkbcommon0 \
    libxcomposite1 \
    libxdamage1 \
    libxfixes3 \
    libxrandr2 \
    libgbm1 \
    libasound2 \
    libpango-1.0-0 \
    libcairo2 \
    poppler-utils \
    curl \
    && rm -rf /var/lib/apt/lists/* \
    && apt-get clean

RUN groupadd --gid ${APP_GID} ${APP_USER} && \
    useradd --uid ${APP_UID} --gid ${APP_GID} --shell /bin/bash --create-home ${APP_USER}

COPY --from=builder --chown=${APP_UID}:${APP_GID} /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY --chown=${APP_UID}:${APP_GID} . .

RUN playwright install chromium --with-deps

RUN mkdir -p /app/output /app/cache /app/data /app/logs && \
    chown -R ${APP_UID}:${APP_GID} /app/output /app/cache /app/data /app/logs

USER ${APP_USER}

ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1
ENV PORT=18765
ENV HOST=0.0.0.0
ENV PYTHONPATH=/app

EXPOSE 18765

HEALTHCHECK --interval=30s --timeout=10s --start-period=30s --retries=3 \
    CMD curl -f http://localhost:18765/health || exit 1

CMD ["python", "server.py"]
