# SPDX-License-Identifier: AGPL-3.0-or-later
# Contexto de build: a pasta agente/. Quatro alvos (feature 005, D-05, 014, D-05, e 016):
#   padrão, sem --target: só Python e a biblioteca padrão. É o ÚLTIMO estágio do arquivo; deixe-o por último.
#   cli (--target cli): soma o Node e as CLIs do Claude e do Codex, para IA_PROVEDOR=claude ou codex.
#   voz (--target voz): soma o motor de voz do Hex, para VOZ_PROVEDOR=hex. O modelo não vem na imagem: ele fica em DADOS_DIR/voz.
#   voz-cli (--target voz-cli): as duas somas, para falar no painel com a assinatura do Claude (IA_PROVEDOR=claude e VOZ_PROVEDOR=hex).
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

# O Node vem da imagem oficial; as CLIs, do npm. A do Claude está na versão conferida na bancada (016); a do Codex ainda não
# foi. Versão vazia deixa a CLI de fora: --build-arg CODEX_CLI=
ARG CLAUDE_CLI=2.1.358
ARG CODEX_CLI=latest
COPY --from=node:22-slim /usr/local/bin/node /usr/local/bin/node
COPY --from=node:22-slim /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
    && npm install -g --no-fund --no-audit \
        ${CLAUDE_CLI:+"@anthropic-ai/claude-code@${CLAUDE_CLI}"} ${CODEX_CLI:+"@openai/codex@${CODEX_CLI}"} \
    && npm cache clean --force
USER 10001


FROM base AS voz

# O pacote oficial do Hex, conferido pela soma. Trocar a versão é trocar também as duas somas.
# A arquitetura vem do dpkg, e não do TARGETARCH: o construtor clássico não o define, e passa por aqui até na imagem padrão.
RUN set -eu; \
    case "$(dpkg --print-architecture)" in \
      arm64) arq=arm64 soma=45e67e84c66a3ac6edbd8a421025f16b08745d559b974fcf6925d5fea8de7bd2 ;; \
      amd64) arq=x64 soma=5efbdb767a7fab0c07316f09d6379ee8f064ff2b62a8f57d1e6fdda9e1f73b09 ;; \
      *) echo "sem pacote do Hex para $(dpkg --print-architecture)" >&2; exit 1 ;; \
    esac; \
    python -c "import sys, urllib.request; urllib.request.urlretrieve(sys.argv[1], '/tmp/hex.deb')" \
      "https://github.com/anomalyco/hex/releases/download/v3.9.1/hex-3.9.1-linux-$arq.deb"; \
    echo "$soma  /tmp/hex.deb" | sha256sum -c -; \
    apt-get update -q; \
    apt-get install -y -q --no-install-recommends /tmp/hex.deb; \
    rm -rf /tmp/hex.deb /var/lib/apt/lists/*
USER 10001


FROM voz AS voz-cli

COPY --from=cli /usr/local/bin/ /usr/local/bin/
COPY --from=cli /usr/local/lib/node_modules/ /usr/local/lib/node_modules/


FROM base

USER 10001
