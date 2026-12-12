# syntax=docker/dockerfile:1
FROM python:3.13-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install '.[local]'

RUN useradd --create-home --uid 10001 quillbird && mkdir /data && chown quillbird /data
USER quillbird

ENV QUILLBIRD_HOST=0.0.0.0 \
    QUILLBIRD_PORT=8000 \
    QUILLBIRD_DATA_DIR=/data
VOLUME ["/data"]
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
  CMD python -c "import urllib.request,sys; urllib.request.urlopen('http://127.0.0.1:8000/api/health'); sys.exit(0)"

LABEL org.opencontainers.image.title="QuillBird" \
      org.opencontainers.image.description="Open-source, self-hostable AI medical scribe" \
      org.opencontainers.image.licenses="Apache-2.0"

CMD ["quillbird"]
