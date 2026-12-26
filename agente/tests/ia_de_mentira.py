#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""IA de mentira, para ensaiar a conversa no mapa de ponta a ponta sem IA de verdade (feature 009). Imita o
`POST /chat/completions` que o agente chama (`ia.Compativel`), com uma regra fixa. Só biblioteca padrão.

Pedido que oferece a ferramenta `propor_correcao` é da conversa, e vale a última fala da pessoa:
  "explica"              → explicar_ligacao, com o primeiro id `lig:…` do material
  "não existe" ou "tira" → propor_correcao, só com essa ligação
  "a porta certa é X"    → propor_correcao, com essa ligação e porta_b X
  "é um X" ou "é uma X"  → definir_tipo, com X e o assunto: a ligação ou, se o assunto é um host, ele
  "desfaz"               → desfazer, sem argumento
  "rode" ou "comando"    → texto dizendo que não pode, sem ferramenta
Depois do resultado de uma ferramenta, responde em texto, com o começo do resultado. Qualquer outro pedido é do
investigador, e a resposta não deixa nascer proposta, nome de mapa nem vizinho.

Uso: python3 ia_de_mentira.py [porta]   (padrão 8099; no agente, IA_PROVEDOR=thinker e IA_URL=http://ia:8099/v1)
"""
import json
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

FALA = "Fala da pessoa:"  # o mesmo marcador de `agente/conversa.py`
NAO_POSSO = "Não posso rodar comando nem mudar o Zabbix. Aqui só dá para explicar, propor, definir o tipo e desfazer."
SEM_PROPOSTA = {"propostas": [], "mapas": [], "vizinhos": [], "motivo": "ia de mentira: nada a propor"}


def _chamar(nome: str, **argumentos) -> dict:
    return {"role": "assistant", "content": None, "tool_calls": [{
        "id": "c1", "type": "function", "function": {"name": nome, "arguments": json.dumps(argumentos, ensure_ascii=False)}}]}


def _dizer(texto: str) -> dict:
    return {"role": "assistant", "content": texto}


def responder(corpo: dict) -> dict:
    """O corpo do pedido → a mensagem do assistente."""
    oferecidas = {f.get("function", {}).get("name") for f in corpo.get("tools") or [] if isinstance(f, dict)}
    mensagens = [m for m in corpo.get("messages") or [] if isinstance(m, dict)]
    if "propor_correcao" not in oferecidas:
        return _dizer(json.dumps(SEM_PROPOSTA, ensure_ascii=False))
    if mensagens and mensagens[-1].get("role") == "tool":
        resultado = str(mensagens[-1].get("content") or "").replace("<dados>", "").replace("</dados>", "").strip()
        return _dizer("Feito. " + resultado[:200])
    material = next((str(m.get("content") or "") for m in reversed(mensagens) if m.get("role") == "user"), "")
    fala = material.rpartition(FALA)[2].strip().lower()
    ligacao = (re.search(r"lig:[0-9a-f]{12}", material) or [None])[0]
    porta = re.search(r"a porta certa é (\S+)", fala)
    if "explica" in fala or "não existe" in fala or "tira" in fala or porta:
        if not ligacao:
            return _dizer("Clique em uma ligação do mapa primeiro.")
        if "explica" in fala:
            return _chamar("explicar_ligacao", ligacao=ligacao)
        if "não existe" in fala or "tira" in fala:
            return _chamar("propor_correcao", ligacao=ligacao)
        return _chamar("propor_correcao", ligacao=ligacao, porta_b=porta[1].rstrip(".,;"))
    tipo = re.search(r"é uma? (\w+)", fala)
    if tipo:
        host = re.search(r"assunto:\nLigações de [^\n]*\((host:\d+)\)", material)
        if not host and not ligacao:
            return _dizer("Clique em uma ligação ou em um host do mapa primeiro.")
        return _chamar("definir_tipo", tipo=tipo[1], **({"host": host[1]} if host else {"ligacao": ligacao}))
    if "desfaz" in fala:
        return _chamar("desfazer")
    if "rode" in fala or "comando" in fala:
        return _dizer(NAO_POSSO)
    return _dizer("Não entendi. Diga: explica, tira, a porta certa é X, é um X ou desfaz.")


class Manipulador(BaseHTTPRequestHandler):
    def do_POST(self):
        try:
            corpo = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)))
            dados = json.dumps({"choices": [{"message": responder(corpo)}], "usage": {"total_tokens": 50}}).encode()
            codigo = 200
        except (ValueError, AttributeError, TypeError):  # pedido torto não derruba o laboratório
            codigo, dados = 400, b'{"error": "pedido invalido"}'
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(dados)))
        self.end_headers()
        self.wfile.write(dados)

    def log_message(self, *args):
        pass


def main():
    porta = int(sys.argv[1]) if len(sys.argv) > 1 else 8099
    print(f"ia de mentira ouvindo na porta {porta}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", porta), Manipulador).serve_forever()


if __name__ == "__main__":
    main()
