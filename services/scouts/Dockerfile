# M4 Scouts (G§4.4): multi-stage, pinned base, non-root. Build from the repo root:
#   docker build -f services/scouts/Dockerfile -t scouts:<sha> .   (decision 0003)
FROM python:3.12.16-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS build
WORKDIR /app
COPY services/scouts/requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt
COPY libs/ /tmp/libs/
RUN pip install --no-cache-dir --no-deps --prefix=/install /tmp/libs

FROM python:3.12.16-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
RUN useradd --create-home --uid 10001 app
WORKDIR /app
COPY --from=build /install /usr/local
COPY services/scouts/src/ ./src/
ENV PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
USER 10001
EXPOSE 8000
CMD ["uvicorn", "scouts.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
