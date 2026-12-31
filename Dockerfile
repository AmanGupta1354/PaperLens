# The website is built first, then copied into the image that runs everything.
FROM node:22-alpine AS website
WORKDIR /src
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend .
RUN npm run build

FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /srv/paperlens/backend

# The normal PyTorch download carries several GB of graphics card files that aren't used here.
RUN pip install torch --index-url https://download.pytorch.org/whl/cpu
COPY backend/requirements.txt .
RUN pip install -r requirements.txt

# Reports and the search model live in volumes, and the app can write nowhere else.
RUN useradd --create-home --uid 10001 paperlens \
    && mkdir -p /data /models \
    && chown paperlens /data /models

COPY backend .
COPY --from=website /src/dist /srv/paperlens/web
COPY LICENSE /srv/paperlens/LICENSE
COPY LICENSE /srv/paperlens/web/LICENSE.txt

USER paperlens
ENV DATA_DIR=/data HF_HOME=/models WEB_DIR=/srv/paperlens/web PORT=8080

EXPOSE 8080
HEALTHCHECK --interval=15s --timeout=5s --start-period=60s --start-interval=2s \
    CMD ["python", "-c", "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/api/config', timeout=4)"]

LABEL org.opencontainers.image.title="PaperLens" \
      org.opencontainers.image.description="Reads research papers, reviews them and answers questions with page citations" \
      org.opencontainers.image.source="https://github.com/AmanGupta1354/PaperLens" \
      org.opencontainers.image.licenses="AGPL-3.0-only"

# Keep this at one process. The arXiv queue and the search index live in it.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1 --no-access-log --no-server-header"]
