FROM python:3.13-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*

# No PyTorch: embeddings run on fastembed/ONNX, which keeps the image small and
# the process around 300 MB — inside a 512 MB free-tier instance.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

ENV FASTEMBED_CACHE_PATH=/app/.fastembed-cache \
    PYTHONUNBUFFERED=1

COPY . .

# Download the embedding model and build the RAG index at build time, so a
# cold start (free instances sleep when idle) only loads files from disk.
RUN python -c "import asyncio; from app.services.rag_service import RAGService; s = RAGService(); asyncio.run(s.initialize()); assert s.index is not None and s.index.ntotal > 0, 'RAG index build failed'; print('RAG index:', s.index.ntotal, 'chunks')"

# Some hosts run the container as a non-root user.
RUN chmod -R a+rwX /app/data /app/.fastembed-cache

EXPOSE 8000

# Hosts inject $PORT (Render: 10000); default to 8000 locally.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
