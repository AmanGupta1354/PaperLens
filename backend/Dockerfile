FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /srv/paperlens/backend

# The normal PyTorch download carries several GB of graphics card files that aren't used here.
RUN pip install torch --index-url https://download.pytorch.org/whl/cpu
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# Reports and the search model live in volumes, and the app can write nowhere else.
RUN useradd --create-home --uid 10001 paperlens \
    && mkdir -p /data /models \
    && chown paperlens /data /models
USER paperlens
ENV DATA_DIR=/data HF_HOME=/models

EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=60s --start-interval=2s \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/config', timeout=4)"]

COPY --from=licence LICENSE /srv/paperlens/LICENSE
LABEL org.opencontainers.image.title="PaperLens backend" \
      org.opencontainers.image.description="Reads research papers, reviews them and answers questions with page citations" \
      org.opencontainers.image.source="https://github.com/AmanGupta1354/PaperLens" \
      org.opencontainers.image.licenses="AGPL-3.0-only"

# Keep this at one process. The queue that spaces out arXiv requests lives in its memory.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--no-access-log"]
