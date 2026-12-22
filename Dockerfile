# Public sample-only demo: one container serves the website and the API.
#   docker build -t medimitra-demo .
#   docker run -p 8000:8000 medimitra-demo        -> http://localhost:8000
# No secrets are needed: DEMO_MODE uses throw-away keys and switches off sign-up, uploads and AI.

FROM node:22-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY backend/requirements.txt ./
RUN pip install -r requirements.txt
COPY backend/app ./app
COPY --from=web /web/dist ./site
RUN useradd --system --create-home runner && mkdir -p /app/data && chown -R runner /app/data
USER runner
ENV ENV=production DEMO_MODE=true FRONTEND_DIST=/app/site CORS_ORIGINS=https://medimitra.invalid \
    DATABASE_URL=sqlite:////app/data/medimitra.db
EXPOSE 8000
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
