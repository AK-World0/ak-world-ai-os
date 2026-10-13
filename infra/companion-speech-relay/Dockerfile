FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY main.py relay_runtime.py stream_providers.py relay_auth.py ./
RUN chmod 0644 /app/main.py /app/relay_runtime.py /app/stream_providers.py /app/relay_auth.py /app/requirements.txt
RUN useradd --system --create-home appuser
USER appuser
CMD exec uvicorn relay_runtime:app --host 0.0.0.0 --port ${PORT:-8080} --workers 1 --ws-max-size 180000 --ws-max-queue 2 --timeout-graceful-shutdown 15
