# ============================================================================
# PocketPulse – tek imajda web sitesi + REST API
#   docker build -t pocketpulse .
#   docker run -p 8001:8001 -v pocketpulse-data:/data -e JWT_SECRET_KEY=... pocketpulse
# ============================================================================

# 1) Frontend'i derle (React + Vite)
FROM node:22-alpine AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm install --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# 2) Python backend + derlenmiş frontend
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TZ=Europe/Istanbul \
    ENVIRONMENT=production \
    PORT=8001 \
    DATABASE_URL=sqlite:////data/pocketpulse.db \
    BACKUP_DIR=/data/backups
RUN apt-get update && apt-get install -y --no-install-recommends tzdata && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY backend/ backend/
COPY --from=frontend /build/dist frontend/dist
RUN mkdir -p /data && useradd --create-home appuser && chown -R appuser /data /app
USER appuser
VOLUME ["/data"]
EXPOSE 8001
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request,os; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\",\"8001\")}/api/health')"
CMD ["sh", "-c", "uvicorn backend.app.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]
