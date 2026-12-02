# M6i ingestion Job (G§4.4): multi-stage, pinned base, non-root. Build from the repo root:
#   docker build -f jobs/ingestion/Dockerfile -t ingestion:<sha> .   (decision 0003)
FROM python:3.12.16-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS build
WORKDIR /app
COPY jobs/ingestion/requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt
COPY libs/ /tmp/libs/
RUN pip install --no-cache-dir --no-deps --prefix=/install /tmp/libs
# Bake the embedding model in: pods other than M5 have no internet (CLAUDE.md §1.7).
RUN PYTHONPATH=$(echo /install/lib/python3.12/site-packages) python -c \
    "from fastembed import TextEmbedding; TextEmbedding('BAAI/bge-small-en-v1.5', cache_dir='/opt/models')"

FROM python:3.12.16-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
RUN useradd --create-home --uid 10001 app
WORKDIR /app
COPY --from=build /install /usr/local
COPY --from=build --chown=10001 /opt/models /opt/models
COPY jobs/ingestion/src/ ./src/
COPY jobs/ingestion/migrations/ ./migrations/
ENV PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HF_HUB_OFFLINE=1
USER 10001
ENTRYPOINT ["python", "-m", "ingestion"]
CMD ["run"]
