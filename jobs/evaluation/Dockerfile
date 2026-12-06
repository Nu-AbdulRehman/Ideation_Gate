# M13 evaluation harness Job (G§7): multi-stage, pinned base, non-root. Build from the repo root:
#   docker build -f jobs/evaluation/Dockerfile -t evaluation:<sha> .
# The labelled set and the baseline are baked in, so a result names the commit it ran against.
FROM python:3.12.16-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS build
WORKDIR /app
COPY jobs/evaluation/requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

FROM python:3.12.16-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
RUN useradd --create-home --uid 10001 app
WORKDIR /app
COPY --from=build /install /usr/local
COPY jobs/evaluation/src/ ./src/
COPY eval/ ./eval/
ENV PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 EVAL_OUT_DIR=/tmp/results
USER 10001
ENTRYPOINT ["python", "-m", "evaluation"]
