FROM python:3.13-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*

# CPU-only PyTorch first. Without this, sentence-transformers pulls the CUDA
# build (~2.5 GB of NVIDIA libraries) that Railway can never use — slow builds,
# slow deploys, slow cold starts.
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Bake the embedding model into the image so a cold start does not download it
# from Hugging Face before RAG can serve.
ENV HF_HOME=/app/.hf-cache
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2')"

COPY . .

# Hugging Face Spaces run the container as uid 1000, not root: the RAG index
# (written to ./data on first boot) and the model cache must be writable.
RUN mkdir -p /app/data && chmod -R a+rwX /app/data /app/.hf-cache

EXPOSE 8000

# Railway injects $PORT; default to 8000 locally.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
