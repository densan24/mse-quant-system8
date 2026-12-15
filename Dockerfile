# Build the React application, then serve it from the Python API container.
FROM node:22-alpine AS web-build
WORKDIR /web
COPY frontend/package.json ./
RUN npm install --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim AS runtime
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/app/src
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends tzdata && rm -rf /var/lib/apt/lists/*
COPY requirements.txt pyproject.toml ./
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
COPY --from=web-build /web/dist /app/frontend/dist
RUN chmod +x /app/start.sh
EXPOSE 8080
CMD ["sh", "/app/start.sh"]
