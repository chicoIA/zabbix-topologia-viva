# SPDX-License-Identifier: AGPL-3.0-or-later
# Contexto de build: a pasta agente/. Dois alvos (feature 005, D-05):
#   padrão, sem --target: só Python e a biblioteca padrão. É o ÚLTIMO estágio do arquivo; deixe-o por último.
#   cli (--target cli): soma o Node e as CLIs do Claude e do Codex, para IA_PROVEDOR=claude ou codex.
FROM python:3.12-slim AS base

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY . /app/agente/
RUN mkdir /dados && chown 10001:10001 /dados

VOLUME /dados
EXPOSE 8090

HEALTHCHECK --interval=30s --timeout=5s --start-period=90s --retries=3 \
    CMD ["python", "-c", "import os,urllib.request;urllib.request.urlopen('http://127.0.0.1:'+os.environ.get('AGENTE_PORTA','8090')+'/saude',timeout=3)"]

CMD ["python", "-m", "agente.servidor"]


FROM base AS cli

# O Node vem da imagem oficial; as CLIs, do npm. Fixe as versões com --build-arg depois de conferidas na bancada.
ARG CLAUDE_CLI=latest
ARG CODEX_CLI=latest
COPY --from=node:22-slim /usr/local/bin/node /usr/local/bin/node
COPY --from=node:22-slim /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
    && npm install -g --no-fund --no-audit "@anthropic-ai/claude-code@${CLAUDE_CLI}" "@openai/codex@${CODEX_CLI}" \
    && npm cache clean --force
USER 10001


FROM base

USER 10001
