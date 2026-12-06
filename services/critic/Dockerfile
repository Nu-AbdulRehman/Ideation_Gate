# M12 critic (G§4.4 pattern): multi-stage, pinned base, non-root. Build from the repo root:
#   docker build -f services/critic/Dockerfile -t critic:<sha> .
FROM python:3.12.16-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS build
WORKDIR /app
COPY services/critic/requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt
COPY libs/ /tmp/libs/
RUN pip install --no-cache-dir --no-deps --prefix=/install /tmp/libs

FROM python:3.12.16-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
RUN useradd --create-home --uid 10001 app
WORKDIR /app
COPY --from=build /install /usr/local
COPY services/critic/src/ ./src/
# Dev default paths; on Kubernetes the ConfigMap is mounted at /etc/ideagate (k8s/base).
COPY config/sources.yaml config/budgets.yaml config/models.yaml ./config/
COPY prompts/claim_check@v1.yaml ./prompts/claim_check@v1.yaml
ENV MODELS_CONFIG=/app/config/models.yaml PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    SOURCES_CONFIG=/app/config/sources.yaml BUDGETS_CONFIG=/app/config/budgets.yaml \
    CLAIM_PROMPT=/app/prompts/claim_check@v1.yaml
USER 10001
EXPOSE 8000
CMD ["uvicorn", "critic.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
