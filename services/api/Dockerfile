FROM python:3.12-slim-bookworm@sha256:139b4d7d7a59d354cc889099e972f4b3e1652b71ee03209024e74c76660d8ac7 AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN python -m pip install --disable-pip-version-check --no-cache-dir --only-binary=:all: --upgrade pip==26.2.1
WORKDIR /app

FROM base AS build
COPY requirements.lock ./
RUN python -m pip install --only-binary=:all: --no-cache-dir --disable-pip-version-check --target=/packages -r requirements.lock

FROM base AS runtime
ENV PYTHONPATH=/packages
COPY --from=build /packages /packages
RUN install -d -o 10001 -g 10001 -m 0700 /app/sam-quota
COPY --chown=10001:10001 app ./app
USER 10001:10001
EXPOSE 8000
CMD ["python","-m","uvicorn","app.main:create_app","--factory","--host","0.0.0.0","--port","8000","--workers","2"]
