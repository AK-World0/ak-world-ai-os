FROM node:22-slim AS agentrouter-claude-cli
RUN npm install -g --include=optional @anthropic-ai/claude-code@2.1.226 @openai/codex@0.148.0 \
    && echo "CLAUDE_LINK=$(command -v claude)" \
    && echo "CLAUDE_REAL=$(readlink -f "$(command -v claude)")" \
    && claude --version \
    && codex --version

FROM python:3.12-slim AS runtime


COPY --from=agentrouter-claude-cli /usr/local/bin/node /usr/local/bin/node
COPY --from=agentrouter-claude-cli /usr/local/bin/claude /usr/local/bin/claude
COPY --from=agentrouter-claude-cli /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -sf /usr/local/lib/node_modules/@openai/codex/bin/codex.js /usr/local/bin/codex \
    && echo "RUNTIME_CLAUDE_LINK=$(command -v claude)" \
    && echo "RUNTIME_CLAUDE_REAL=$(readlink -f "$(command -v claude)")" \
    && node --version \
    && claude --version \
    && codex --version


ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends chromium-headless-shell fonts-dejavu-core fonts-liberation \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system akworld \
    && useradd --system --gid akworld --create-home akworld
WORKDIR /app/apps/api

COPY apps/api/pyproject.toml ./pyproject.toml
COPY apps/api/app ./app
RUN python -m pip install --upgrade pip && python -m pip install .

COPY apps/api/alembic ./alembic
COPY apps/api/alembic.ini ./alembic.ini
COPY apps/api/scripts ./scripts
COPY apps/api/openapi.json ./openapi.json

RUN mkdir -p /app/apps/api/data && chown -R akworld:akworld /app
USER akworld

EXPOSE 8000
HEALTHCHECK --interval=20s --timeout=5s --start-period=20s --retries=5 \
  CMD python scripts/check_api_readiness.py

CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers ${API_WORKERS:-2} --proxy-headers --forwarded-allow-ips=*"]
