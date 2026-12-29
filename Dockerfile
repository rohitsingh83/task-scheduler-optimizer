FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci
COPY frontend .
RUN npm run build

FROM python:3.13-slim
WORKDIR /app
ENV MUHURAT_CACHE=/app/cache PYTHONPATH=/app/backend NUMBA_CPU_NAME=generic PYTHONDONTWRITEBYTECODE=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend backend
COPY data data
# Compile now, for any x86 or ARM processor, so the first request does not wait.
RUN python -m muhurat.warm
COPY --from=web /web/dist frontend/dist
EXPOSE 8000
CMD ["sh", "-c", "uvicorn muhurat.api:app --host 0.0.0.0 --port ${PORT:-8000}"]
