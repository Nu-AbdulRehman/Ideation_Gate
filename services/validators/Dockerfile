# M9 validators (G§4.4 pattern): multi-stage, pinned base, non-root. Build from the repo root:
#   docker build -f services/validators/Dockerfile -t validators:<sha> .
FROM python:3.12.16-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS build
WORKDIR /app
COPY services/validators/requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt
COPY libs/ /tmp/libs/
RUN pip install --no-cache-dir --no-deps --prefix=/install /tmp/libs

FROM python:3.12.16-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
RUN useradd --create-home --uid 10001 app
WORKDIR /app
COPY --from=build /install /usr/local
COPY services/validators/src/ ./src/
COPY config/effort.yaml ./config/effort.yaml
COPY config/analyst.yaml ./config/analyst.yaml
COPY prompts/components@v1.yaml ./prompts/components@v1.yaml
ENV PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    EFFORT_CONFIG=/app/config/effort.yaml ANALYST_CONFIG=/app/config/analyst.yaml \
    COMPONENTS_PROMPT=/app/prompts/components@v1.yaml
USER 10001
EXPOSE 8000
CMD ["uvicorn", "validators.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
