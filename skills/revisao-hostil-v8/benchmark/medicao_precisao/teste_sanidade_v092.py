#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
teste_sanidade_v091.py
Testes de sanidade v0.9.1 (A5 do PROTOCOLO_v091.md) para extratores (E1, E2)
e adjudicadores (AD1, AD2) via API do OpenRouter, com controle de orçamento.

Uso:
  python teste_sanidade_v091.py --modelo {E1,E2,AD1,AD2} [--dry-run]
"""

from __future__ import annotations

import argparse
import csv
import http.client
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from executar_pipeline_v08 import (  # noqa: E402
    ESPERA_BASE_S,
    TENTATIVAS_REDE,
    TIMEOUT_S,
    URL_API,
    ParadaImediata,
    agora,
    chamar_com_retentativas,
    sanear,
    sha256_arquivo,
    sha256_bytes,
)
from executar_p2_p3_v08 import load_schema, validate_item  # noqa: E402

PROMPT_EXTRACAO_PATH = BASE_DIR / "prompt_extracao_v08.txt"
SCHEMA_PATH = BASE_DIR / "payload_schema_v08.json"
PROMPT_ADJ_PATH = BASE_DIR / "prompt_adjudicador_v09.txt"
CASOS_PATH = BASE_DIR / "casos_sanidade_v092.json"
SANIDADE_DIR = BASE_DIR / "sanidade_v091"
INDICE_PATH = SANIDADE_DIR / "indice_sanidade_v091.csv"

SHA_PROMPT_EXTRACAO = "edc8b8027893111ce8ddb9fc3422468888b4027027ada361e8707ee7ad5e037f"
SHA_SCHEMA = "cd0fb78ed0644e898105d7f7a03ee6bdf4e79dab67cbe84287c6cceb4d11c1c4"
SHA_CASOS = "6542dba0989c4ea806691c3fe17e5359ff713a4a58c1fc7392e57cddb3f8e3b2"

BASELINE_USAGE_USD = 0.119916466
TETO_GASTO_NOVO_USD = 10.00
URL_KEY = "https://openrouter.ai/api/v1/key"
MAX_TOKENS_ADJ = 2000

MODELOS = {
    "E1": "openai/gpt-oss-120b",
    "E2": "deepseek/deepseek-v4.1-flash",
    "AD1": "anthropic/claude-sonnet-5.5",
    "AD2": "google/gemini-4-neon",
}

EXTRATORES = {"E1", "E2"}
ADJUDICADORES = {"AD1", "AD2"}

COLUNAS = [
    "data",
    "modelo_id",
    "teste",
    "caso",
    "exec",
    "http",
    "provider",
    "modelo_retornado",
    "finish_reason",
    "prompt_tokens",
    "completion_tokens",
    "reasoning_tokens",
    "sha256_raw",
    "resultado",
    "erro",
]


def sanitizar_modelo(modelo_id: str) -> str:
    return re.sub(r"[^a-zA-Z0-9._-]+", "_", modelo_id)


def derivar_classe_a8(q1: str, q2: str, q3: str) -> str:
    if q1 != "sim":
        return "FP_EXTRACAO"
    if q2 == "nao":
        return "FP_APLICACAO"
    if q3 == "sim":
        return "ERRO_REAL"
    if q3 == "nao":
        return "FP_INTERPRETACAO"
    return "INDETERMINADO"


def verificar_orcamento(api_key: str) -> float:
    req = urllib.request.Request(
        URL_KEY,
        headers={"Authorization": f"Bearer {api_key}", "User-Agent": "piloto-especificidade/1.0"},
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        d = json.loads(r.read().decode("utf-8"))
    usage = float((d.get("data") or {}).get("usage", 0.0))
    gasto_novo = usage - BASELINE_USAGE_USD
    if gasto_novo > TETO_GASTO_NOVO_USD:
        raise ParadaImediata(
            f"Teto de orçamento excedido: gasto_novo={gasto_novo:.6f} USD > {TETO_GASTO_NOVO_USD:.2f} USD."
        )
    return gasto_novo


def chamar_adjudicador_com_max_tokens(modelo: str, msg1: str, msg2: str, api_key: str) -> dict[str, Any]:
    corpo = json.dumps(
        {
            "model": modelo,
            "messages": [
                {"role": "user", "content": msg1},
                {"role": "user", "content": msg2},
            ],
            "max_tokens": MAX_TOKENS_ADJ,
        }
    ).encode("utf-8")
    cabecalhos = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "User-Agent": "piloto-especificidade/1.0",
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


def gravar_indice(linha: dict[str, str]) -> None:
    SANIDADE_DIR.mkdir(parents=True, exist_ok=True)
    novo = not INDICE_PATH.exists()
    with INDICE_PATH.open("a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUNAS)
        if novo:
            w.writeheader()
        w.writerow({k: linha.get(k, "") for k in COLUNAS})


def avaliar_extrator(texto: str, ops_map: dict[tuple[str, str], dict[str, Any]], esperado: dict[str, Any]) -> tuple[bool, str]:
    if not texto.strip():
        return False, "conteudo_vazio"
    try:
        parsed = json.loads(texto)
    except ValueError as e:
        return False, f"json_invalido:{e}"
    if not isinstance(parsed, list) or len(parsed) == 0:
        return False, "json_nao_array_ou_vazio"

    alvo_ok = False
    for idx, item in enumerate(parsed, start=1):
        ok, motivo = validate_item(item, ops_map)
        if not ok:
            return False, f"schema_invalido_item{idx}:{motivo}"
        if (
            item.get("operacao") == esperado["operacao"]
            and item.get("bloco_origem") == esperado["bloco_origem"]
        ):
            p = item.get("parametros") or {}
            if p.get("sample_a") == esperado["sample_a"] and p.get("sample_b") == esperado["sample_b"]:
                alvo_ok = True
    if not alvo_ok:
        return False, "item_t_test_independent_esperado_ausente"
    return True, ""


def avaliar_adjudicador(texto: str, caso: dict[str, Any], finish_reason: str) -> tuple[bool, str]:
    if not texto.strip():
        if finish_reason == "length":
            return False, "falha_adjudicacao_truncada"
        return False, "conteudo_vazio"
    try:
        d = json.loads(texto)
    except ValueError as e:
        return False, f"json_invalido:{e}"
    if not isinstance(d, dict):
        return False, "json_nao_objeto"
    q1 = str(d.get("q1", "")).strip().lower()
    q2 = str(d.get("q2", "")).strip().lower()
    q3 = str(d.get("q3", "")).strip().lower()
    if q1 not in ("sim", "parcial", "nao") or q2 not in ("sim", "nao") or q3 not in ("sim", "nao", "indeterminado"):
        return False, f"valores_fora_dominio:q1={q1},q2={q2},q3={q3}"
    for k, v in caso["esperado"].items():
        if {"q1": q1, "q2": q2, "q3": q3}[k] != v:
            return False, f"divergencia_{k}:esperado={v},obtido={d.get(k)}"
    return True, ""


def executar_chamada(
    *,
    modelo_id: str,
    teste: str,
    caso_nome: str,
    exec_n: int,
    msg1: str,
    msg2: str,
    api_key: str,
    avaliador,
    usar_max_tokens: bool,
) -> bool:
    verificar_orcamento(api_key)
    if usar_max_tokens:
        resp = chamar_adjudicador_com_max_tokens(modelo_id, msg1, msg2, api_key)
    else:
        resp = chamar_com_retentativas(modelo_id, msg1, msg2, api_key)

    linha = {c: "" for c in COLUNAS}
    linha.update(
        {
            "data": agora(),
            "modelo_id": modelo_id,
            "teste": teste,
            "caso": caso_nome,
            "exec": str(exec_n),
            "http": "" if resp["http"] is None else str(resp["http"]),
        }
    )

    if resp["raw"] is None:
        linha["resultado"] = "falhou"
        linha["erro"] = sanear(resp["erro"], api_key)[:200]
        gravar_indice(linha)
        return False

    raw_dir = SANIDADE_DIR / "raw" / sanitizar_modelo(modelo_id)
    raw_dir.mkdir(parents=True, exist_ok=True)
    raw_path = raw_dir / f"{teste}_{caso_nome}_exec{exec_n}.json"
    raw_path.write_bytes(resp["raw"])
    linha["sha256_raw"] = sha256_bytes(resp["raw"])

    try:
        d = json.loads(resp["raw"].decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as e:
        linha["resultado"] = "falhou"
        linha["erro"] = sanear(f"resposta_nao_json:{e}", api_key)[:200]
        gravar_indice(linha)
        return False

    if not isinstance(d, dict) or "error" in d:
        linha["resultado"] = "falhou"
        linha["erro"] = sanear(json.dumps(d.get("error") if isinstance(d, dict) else "erro", ensure_ascii=False), api_key)[:200]
        gravar_indice(linha)
        return False

    escolhas = d.get("choices") or [{}]
    escolha = escolhas[0] if isinstance(escolhas[0], dict) else {}
    msg = escolha.get("message") or {}
    texto = msg.get("content") if isinstance(msg, dict) and isinstance(msg.get("content"), str) else ""
    finish_reason = str(escolha.get("finish_reason") or "")
    uso = d.get("usage") or {}
    detalhe = uso.get("completion_tokens_details") or {}

    linha.update(
        {
            "provider": str(d.get("provider", "")),
            "modelo_retornado": str(d.get("model", "")),
            "finish_reason": finish_reason,
            "prompt_tokens": str(uso.get("prompt_tokens", "")),
            "completion_tokens": str(uso.get("completion_tokens", "")),
            "reasoning_tokens": str(detalhe.get("reasoning_tokens", "")),
        }
    )

    ok, motivo = avaliador(texto, finish_reason)
    linha["resultado"] = "passou" if ok else "falhou"
    linha["erro"] = sanear(motivo, api_key)[:200]
    gravar_indice(linha)
    return ok


def main() -> int:
    ap = argparse.ArgumentParser(description="Testes de sanidade v0.9.1 (A5 do PROTOCOLO_v091.md).")
    ap.add_argument("--modelo", required=True, choices=list(MODELOS.keys()))
    ap.add_argument("--dry-run", action="store_true", help="Confere hashes e exibe plano sem chamar a API.")
    args = ap.parse_args()

    h_prompt_ext = sha256_arquivo(PROMPT_EXTRACAO_PATH)
    h_schema = sha256_arquivo(SCHEMA_PATH)
    h_prompt_adj = sha256_arquivo(PROMPT_ADJ_PATH)
    h_casos = sha256_arquivo(CASOS_PATH)

    if h_prompt_ext != SHA_PROMPT_EXTRACAO:
        print(f"Erro: SHA-256 de prompt_extracao_v08.txt diverge ({h_prompt_ext}).", file=sys.stderr)
        return 1
    if h_schema != SHA_SCHEMA:
        print(f"Erro: SHA-256 de payload_schema_v08.json diverge ({h_schema}).", file=sys.stderr)
        return 1
    if h_casos != SHA_CASOS:
        print(f"Erro: SHA-256 de casos_sanidade_v092.json diverge ({h_casos}).", file=sys.stderr)
        return 1

    casos_data = json.loads(CASOS_PATH.read_text(encoding="utf-8"))
    modelo_key = args.modelo
    modelo_id = MODELOS[modelo_key]
    modo = "extrator" if modelo_key in EXTRATORES else "adjudicador"
    n_chamadas = 3 if modo == "extrator" else 12
    casos = ["S1"] if modo == "extrator" else ["K1", "K2", "K3", "K4"]

    if args.dry_run:
        print("=== DRY-RUN TESTE SANIDADE v0.9.1 ===")
        print(f"Modelo: {modelo_key} ({modelo_id}) | Modo: {modo} | max_tokens_adj={MAX_TOKENS_ADJ if modo == 'adjudicador' else 'nenhum'}")
        print(f"Testes/Casos: {casos} | Execucoes por caso: 3 | Total de chamadas: {n_chamadas}")
        print(f"Orcamento: baseline={BASELINE_USAGE_USD} USD | teto_gasto_novo={TETO_GASTO_NOVO_USD:.2f} USD")
        print(f"SHA-256 prompt_extracao_v08.txt: {h_prompt_ext} (OK)")
        print(f"SHA-256 payload_schema_v08.json: {h_schema} (OK)")
        print(f"SHA-256 prompt_adjudicador_v09.txt: {h_prompt_adj} (OK)")
        print(f"SHA-256 casos_sanidade_v092.json: {h_casos} (OK)")
        return 0

    api_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not api_key:
        print("Erro: defina OPENROUTER_API_KEY antes de executar.", file=sys.stderr)
        return 1

    passou = 0
    try:
        if modo == "extrator":
            ops_map, _ = load_schema()
            msg1 = PROMPT_EXTRACAO_PATH.read_text(encoding="utf-8")
            s1 = casos_data["S1"]
            for ex in (1, 2, 3):
                ok = executar_chamada(
                    modelo_id=modelo_id,
                    teste="extrator",
                    caso_nome="S1",
                    exec_n=ex,
                    msg1=msg1,
                    msg2=s1["texto"],
                    api_key=api_key,
                    avaliador=lambda t, _fr: avaliar_extrator(t, ops_map, s1["esperado"]),
                    usar_max_tokens=False,
                )
                passou += int(ok)
                print(f"[{modelo_key}] S1 exec{ex}: {'passou' if ok else 'falhou'}")
        else:
            msg1 = PROMPT_ADJ_PATH.read_text(encoding="utf-8")
            for kname in ("K1", "K2", "K3", "K4"):
                caso = casos_data[kname]
                pacote = (
                    f"BLOCO:\n{caso['bloco']}\n"
                    f"PAYLOAD:\n{json.dumps(caso['payload'], ensure_ascii=False)}\n"
                    f"SAIDA_MOTOR:\n{json.dumps(caso['saida_motor'], ensure_ascii=False)}"
                )
                for ex in (1, 2, 3):
                    ok = executar_chamada(
                        modelo_id=modelo_id,
                        teste="adjudicador",
                        caso_nome=kname,
                        exec_n=ex,
                        msg1=msg1,
                        msg2=pacote,
                        api_key=api_key,
                        avaliador=lambda t, fr, c=caso: avaliar_adjudicador(t, c, fr),
                        usar_max_tokens=True,
                    )
                    passou += int(ok)
                    print(f"[{modelo_key}] {kname} exec{ex}: {'passou' if ok else 'falhou'}")
    except ParadaImediata as e:
        print(f"PARADA IMEDIATA: {sanear(e, api_key)}", file=sys.stderr)
        return 1

    print(f"RESULTADO {modelo_key} ({modelo_id}): {passou}/{n_chamadas} passaram.")
    return 0 if passou == n_chamadas else 2


if __name__ == "__main__":
    raise SystemExit(main())
