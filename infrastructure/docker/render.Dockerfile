FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app/backend:/app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    gdal-bin \
    libgdal-dev \
    libgeos-dev \
    libproj-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY backend/requirements-render.txt /app/backend/requirements-render.txt
RUN pip install --upgrade pip && pip install -r /app/backend/requirements-render.txt

COPY backend /app/backend
COPY ml /app/ml
COPY data /app/data
COPY scripts /app/scripts
COPY docs /app/docs
COPY MODEL_CARD.md /app/MODEL_CARD.md
COPY DATA_SOURCES.md /app/DATA_SOURCES.md

RUN mkdir -p /app/backend/storage /app/ml/artifacts /app/data/chroma

WORKDIR /app/backend
EXPOSE 10000

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-10000}"]
