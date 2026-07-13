FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app/apps/api

RUN groupadd --system akworld && useradd --system --gid akworld --create-home akworld
WORKDIR /app

COPY apps/api/pyproject.toml ./apps/api/pyproject.toml
COPY apps/api/app ./apps/api/app
RUN python -m pip install --upgrade pip && python -m pip install ./apps/api

COPY apps/api/scripts/check_worker_health.py ./apps/api/scripts/check_worker_health.py
COPY apps/worker ./apps/worker
RUN chown -R akworld:akworld /app
USER akworld

HEALTHCHECK --interval=20s --timeout=5s --start-period=30s --retries=5 \
  CMD python apps/api/scripts/check_worker_health.py

CMD ["python", "apps/worker/run.py"]
