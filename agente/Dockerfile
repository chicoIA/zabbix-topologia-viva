# SPDX-License-Identifier: AGPL-3.0-or-later
# Contexto de build: a pasta agente/. Sem dependências: só a biblioteca padrão.
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY . /app/agente/
RUN mkdir /dados && chown 10001:10001 /dados

USER 10001
VOLUME /dados
EXPOSE 8090

HEALTHCHECK --interval=30s --timeout=5s --start-period=90s --retries=3 \
    CMD ["python", "-c", "import os,urllib.request;urllib.request.urlopen('http://127.0.0.1:'+os.environ.get('AGENTE_PORTA','8090')+'/saude',timeout=3)"]

CMD ["python", "-m", "agente.servidor"]
