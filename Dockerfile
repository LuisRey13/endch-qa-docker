FROM python:3.11-slim

WORKDIR /app

# Dependencias del sistema necesarias para chromadb / sentence-transformers
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Descarga el modelo de embeddings durante el build para que quede cacheado
# en la imagen y el arranque del contenedor sea rápido y no dependa de internet.
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('paraphrase-multilingual-mpnet-base-v2')"

COPY app /app

RUN mkdir -p /app/data

EXPOSE 3339

ENV PORT=3339
CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT}"]