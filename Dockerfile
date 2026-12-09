# Single-container image for hosts like Render (see render.yaml): the API also serves the built React app,
# so the whole product is one URL and the browser needs no CORS. docker-compose.yml is the other way to run it
# (nginx + API + Postgres as separate containers) and does not use this file.

# ---- build the web app ----
FROM node:22-alpine AS web
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ .
# Empty = call the API on the same origin
ENV VITE_API_URL=""
RUN npm run build

# ---- API + static files ----
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 STATIC_DIR=/app/static
WORKDIR /app

COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/app ./app
COPY --from=web /web/dist ./static

# Run as an unprivileged user
RUN useradd --create-home appuser && chown -R appuser /app
USER appuser

EXPOSE 8000
# $PORT is set by the host (Render uses 10000); 8000 locally
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
