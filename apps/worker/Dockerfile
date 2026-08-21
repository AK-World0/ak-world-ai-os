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
