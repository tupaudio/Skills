
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
executar_pipeline_v08.py
Etapa P1 (extração) do piloto v0.8.

- Extratores: openai/gpt-oss-120b e deepseek/deepseek-v4-pro (OpenRouter).
- Controles: 20 do manifesto_piloto_v05.csv (conjunto = piloto_controle). C31 não entra.
- 3 execuções por controle e por extrator, cada uma uma requisição independente:
    mensagem 1 (user): prompt_extracao_v08.txt
    mensagem 2 (user): controles_v05/<id>.txt
  Sem temperature, max_tokens ou outros parâmetros.
- Não executa motores, não valida o payload (isso é P2) e não lê saídas anteriores.
- Reexecuta apenas falhas técnicas (rede, HTTP 429/5xx). Nunca reexecuta por conteúdo,
  exceto no limite MAX_REEXEC_CONTEUDO, que precisa estar declarado no protocolo.
- Se um arquivo de saída já existir, ele é renomeado (não sobrescrito).
"""

import argparse
import csv
import hashlib
import http.client
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
PROMPT_PATH = BASE / "prompt_extracao_v08.txt"
SCHEMA_PATH = BASE / "payload_schema_v08.json"
MANIFESTO_PATH = BASE / "manifesto_piloto_v05.csv"
CONTROLES_DIR = BASE / "controles_v05"
SAIDA_DIR = BASE / "extracoes_v08"
INDICE_PATH = SAIDA_DIR / "indice_extracao_v08.csv"

URL_API = "https://openrouter.ai/api/v1/chat/completions"
EXTRATORES = {
    "gpt_oss_120b": "openai/gpt-oss-120b",
    "deepseek_v4_pro": "deepseek/deepseek-v4-pro",
    "nemotron_35_lightning_free": "nvidia/nemotron-3.5-lightning:free",
}
EXECUCOES = [1, 2, 3]

SHA_PROMPT = "edc8b8027893111ce8ddb9fc3422468888b4027027ada361e8707ee7ad5e037f"
SHA_SCHEMA = "cd0fb78ed0644e898105d7f7a03ee6bdf4e79dab67cbe84287c6cceb4d11c1c4"

# PENDENTE DE DECISÃO (declarar no protocolo antes da execução):
# quantas reexecuções são feitas quando a saída vem truncada (finish_reason=length)
# ou vazia. 1 = reexecuta uma vez; 0 = vira falha_definitiva sem reexecução.
MAX_REEXEC_CONTEUDO = 1

TENTATIVAS_REDE = 3
ESPERA_BASE_S = 20
TIMEOUT_S = 900

COLUNAS = [
    "data_inicio", "id", "extrator", "modelo_solicitado", "exec", "status",
    "tentativas_tecnicas", "http", "modelo_retornado", "provider", "finish_reason",
    "prompt_tokens", "completion_tokens", "reasoning_tokens", "json_valido",
    "bytes_saida", "sha256_saida", "sha256_raw", "sha256_prompt", "sha256_controle",
    "erro",
]

class ParadaImediata(Exception):
    """Credencial, saldo ou acesso: para a execução inteira."""

def sha256_bytes(dados):
    return hashlib.sha256(dados).hexdigest()

def sha256_arquivo(caminho):
    return sha256_bytes(caminho.read_bytes())

def agora():
    return datetime.now().astimezone().isoformat(timespec="seconds")

def sanear(texto, api_key):
    texto = str(texto)
    return texto.replace(api_key, "***") if api_key else texto

def verificar_entradas():
    if sha256_arquivo(PROMPT_PATH) != SHA_PROMPT:
        raise SystemExit("prompt_extracao_v08.txt diverge do SHA-256 congelado. Pare.")
    if sha256_arquivo(SCHEMA_PATH) != SHA_SCHEMA:
        raise SystemExit("payload_schema_v08.json diverge do SHA-256 congelado. Pare.")

def carregar_controles():
    with open(MANIFESTO_PATH, encoding="utf-8", newline="") as f:
        linhas = list(csv.DictReader(f))
    controles = [l for l in linhas if l.get("conjunto") == "piloto_controle"]
    if len(controles) != 20:
        raise SystemExit(f"Esperado 20 controles piloto_controle, encontrado {len(controles)}.")
    for c in controles:
        arq = CONTROLES_DIR / f"{c['id']}.txt"
        if not arq.exists():
            raise SystemExit(f"Arquivo ausente: {arq}")
        if sha256_arquivo(arq) != c["sha256_txt"].strip().lower():
            raise SystemExit(f"SHA-256 de {arq.name} diverge do manifesto. Pare.")
    return controles

def ler_indice():
    if not INDICE_PATH.exists():
        return []
    with open(INDICE_PATH, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))

def gravar_indice(linha):
    SAIDA_DIR.mkdir(parents=True, exist_ok=True)
    novo = not INDICE_PATH.exists()
    with open(INDICE_PATH, "a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUNAS)
        if novo:
            w.writeheader()
        w.writerow({k: linha.get(k, "") for k in COLUNAS})

def registros_da_chave(linhas, extrator, cid, n):
    return [l for l in linhas
            if l["extrator"] == extrator and l["id"] == cid and l["exec"] == str(n)]

def estado_chave(linhas, extrator, cid, n):
    """'valido' | 'falha_definitiva' | 'pendente'."""
    prev = registros_da_chave(linhas, extrator, cid, n)
    if any(p["status"] == "valido" for p in prev):
        return "valido"
    falhas_conteudo = sum(1 for p in prev if p["status"] in ("truncado", "vazio"))
    if falhas_conteudo > MAX_REEXEC_CONTEUDO:
        return "falha_definitiva"
    return "pendente"

def preservar_anterior(caminho):
    """Renomeia arquivo existente em vez de sobrescrever (evita perda como na v0.7)."""
    if caminho.exists():
        h = sha256_arquivo(caminho)[:12]
        caminho.rename(caminho.with_name(f"{caminho.stem}_anterior_{h},{caminho.suffix}"))

def chamar_com_retentativas(modelo, prompt_txt, controle_txt, api_key):
    corpo = json.dumps({
        "model": modelo,
        "messages": [
            {"role": "user", "content": prompt_txt},
            {"role": "user", "content": controle_txt},
        ],
    }, ensure_ascii=False).encode("utf-8")
    cabecalhos = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    ultimo = ""
    for tentativa in range(1, TENTATIVAS_REDE + 1):
        req = urllib.request.Request(URL_API, data=corpo, method="POST", headers=cabecalhos)
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
                return {"tentativas": tentativa, "http": r.status, "raw": r.read(), "erro": ""}
        except urllib.error.HTTPError as e:
            if e.code in (401, 402, 403):
                raise ParadaImediata(f"HTTP {e.code} (credencial, saldo ou acesso).")
            if e.code == 429 or e.code >= 500:
                ultimo = f"HTTP {e.code}"
                time.sleep(ESPERA_BASE_S * tentativa)
                continue
            return {"tentativas": tentativa, "http": e.code, "raw": None, "erro": f"HTTP {e.code}"}
        except (OSError, http.client.HTTPException) as e:
            ultimo = type(e).__name__
            time.sleep(ESPERA_BASE_S * tentativa)
    return {"tentativas": TENTATIVAS_REDE, "http": None, "raw": None, "erro": ultimo}

def executar_uma(extrator, cid, n, prompt_txt, controle_txt, sha_prompt, sha_ctrl, api_key):
    modelo = EXTRATORES[extrator]
    linha = {col: "" for col in COLUNAS}
    linha.update({
        "data_inicio": agora(), "id": cid, "extrator": extrator,
        "modelo_solicitado": modelo, "exec": str(n),
        "sha256_prompt": sha_prompt, "sha256_controle": sha_ctrl,
    })

    resp = chamar_com_retentativas(modelo, prompt_txt, controle_txt, api_key)
    linha["tentativas_tecnicas"] = str(resp["tentativas"])
    linha["http"] = "" if resp["http"] is None else str(resp["http"])

    if resp["raw"] is None:
        linha["status"] = "falha_rede" if resp["http"] is None else "falha_http"
        linha["erro"] = sanear(resp["erro"], api_key)[:200]
        return linha

    raw_path = SAIDA_DIR / "raw" / extrator / f"{cid}_exec{n}.json"
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    preservar_anterior(raw_path)
    raw_path.write_bytes(resp["raw"])
    linha["sha256_raw"] = sha256_bytes(resp["raw"])

    try:
        d = json.loads(resp["raw"].decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        linha["status"] = "falha_api"
        linha["erro"] = "resposta_nao_json"
        return linha

    if not isinstance(d, dict) or "error" in d:
        erro = d.get("error") if isinstance(d, dict) else "resposta_invalida"
        linha["status"] = "falha_api"
        linha["erro"] = sanear(json.dumps(erro, ensure_ascii=False), api_key)[:200]
        return linha

    linha["modelo_retornado"] = str(d.get("model", ""))
    linha["provider"] = str(d.get("provider", ""))

    escolhas = d.get("choices") or [{}]
    escolha = escolhas[0] if isinstance(escolhas[0], dict) else {}
    finish = str(escolha.get("finish_reason") or "")
    mensagem = escolha.get("message") or {}
    conteudo = mensagem.get("content") if isinstance(mensagem, dict) else None
    texto = conteudo if isinstance(conteudo, str) else ""

    uso = d.get("usage") or {}
    detalhe = uso.get("completion_tokens_details") or {}
    linha.update({
        "finish_reason": finish,
        "prompt_tokens": str(uso.get("prompt_tokens", "")),
        "completion_tokens": str(uso.get("completion_tokens", "")),
        "reasoning_tokens": str(detalhe.get("reasoning_tokens", "")),
    })

    if texto.strip() == "":
        status = "vazio"
    elif finish == "length":
        status = "truncado"
    else:
        status = "valido"

    txt_path = SAIDA_DIR / extrator / f"{cid}_exec{n}.txt"
    txt_path.parent.mkdir(parents=True, exist_ok=True)
    preservar_anterior(txt_path)
    dados = texto.encode("utf-8")
    txt_path.write_bytes(dados)

    try:
        json.loads(texto)
        json_ok = "sim"
    except ValueError:
        json_ok = "nao"

    linha.update({
        "status": status,
        "bytes_saida": str(len(dados)),
        "sha256_saida": sha256_bytes(dados),
        "json_valido": json_ok,
    })
    return linha

def main():
    ap = argparse.ArgumentParser(description="Etapa P1 (extração) do piloto v0.8 via OpenRouter.")
    ap.add_argument("--extrator", choices=["todos", *EXTRATORES], default="todos")
    ap.add_argument("--controle", action="append", help="ID do controle (repetível). Ex.: --controle CTL01")
    ap.add_argument("--exec", type=int, choices=EXECUCOES, action="append", help="Execução (repetível).")
    ap.add_argument("--limite", type=int, default=0, help="Máximo de execuções nesta chamada (teste).")
    ap.add_argument("--dry-run", action="store_true", help="Mostra o plano; não chama a API.")
    args = ap.parse_args()

    verificar_entradas()
    controles = carregar_controles()
    if args.controle:
        controles = [c for c in controles if c["id"] in args.controle]
        if not controles:
            raise SystemExit("Controle não encontrado no piloto.")

    extratores = list(EXTRATORES) if args.extrator == "todos" else [args.extrator]
    execucoes = args.exec or EXECUCOES
    plano = [(e, c["id"], n) for e in extratores for c in controles for n in execucoes]
    if args.limite:
        plano = plano[:args.limite]

    api_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not args.dry_run and not api_key:
        raise SystemExit("Defina OPENROUTER_API_KEY nesta sessão do PowerShell antes de executar.")

    prompt_txt = PROMPT_PATH.read_text(encoding="utf-8")
    sha_prompt = sha256_arquivo(PROMPT_PATH)
    cache = {}
    for c in controles:
        b = (CONTROLES_DIR / f"{c['id']}.txt").read_bytes()
        cache[c["id"]] = (b.decode("utf-8"), sha256_bytes(b))

    linhas = ler_indice()
    SAIDA_DIR.mkdir(parents=True, exist_ok=True)

    try:
        for extrator, cid, n in plano:
            estado = estado_chave(linhas, extrator, cid, n)
            if estado != "pendente":
                print(f"[pula]  {extrator:16} {cid} exec{n} ({estado})")
                continue
            if args.dry_run:
                print(f"[plano] {extrator:16} {cid} exec{n}")
                continue

            controle_txt, sha_ctrl = cache[cid]
            linha = executar_uma(extrator, cid, n, prompt_txt, controle_txt,
                                 sha_prompt, sha_ctrl, api_key)
            gravar_indice(linha)
            linhas.append(linha)
            print(f"[{linha['status']:10}] {extrator:16} {cid} exec{n} "
                  f"tok={linha['completion_tokens']} provider={linha['provider']} "
                  f"finish={linha['finish_reason']}")
    except ParadaImediata as e:
        print(f"\nPARADA: {sanear(e, api_key)}. Linhas já gravadas foram preservadas.")
        sys.exit(1)
    except KeyboardInterrupt:
        print("\nInterrompido. Rode de novo: as execuções pendentes são retomadas.")
        sys.exit(1)

    contagem = {"valido": 0, "falha_definitiva": 0, "pendente": 0}
    for extrator, cid, n in plano:
        contagem[estado_chave(linhas, extrator, cid, n)] += 1
    print("\nResumo (por chave extrator x controle x execução):")
    for k, v in contagem.items():
        print(f"  {k}: {v}")

if __name__ == "__main__":
    main()
