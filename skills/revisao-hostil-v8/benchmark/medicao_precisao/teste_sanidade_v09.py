#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
teste_sanidade_v09.py
Testes de sanidade (A5.1 e A5.2 do PROTOCOLO_v09.md) para extratores (E1, E2, R1)
e adjudicadores (AD1, AD2) via API do OpenRouter.

Uso:
  python teste_sanidade_v09.py --modelo {E1,E2,R1,AD1,AD2} [--dry-run]
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from executar_pipeline_v08 import (  # noqa: E402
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
SANIDADE_DIR = BASE_DIR / "sanidade_v09"
INDICE_PATH = SANIDADE_DIR / "indice_sanidade_v09.csv"

SHA_PROMPT_EXTRACAO = "edc8b8027893111ce8ddb9fc3422468888b4027027ada361e8707ee7ad5e037f"
SHA_SCHEMA = "cd0fb78ed0644e898105d7f7a03ee6bdf4e79dab67cbe84287c6cceb4d11c1c4"

MODELOS = {
    "E1": "nvidia/nemotron-3-ultra-550b-a55b:free",
    "E2": "baidu/ernie-5.5-flash-preview:free",
    "R1": "nvidia/nemotron-3.5-lightning:free",
    "AD1": "recursive/flint-v1.0:free",
    "AD2": "google/gemini-4-neon",
}

EXTRATORES = {"E1", "E2", "R1"}
ADJUDICADORES = {"AD1", "AD2"}

TEXTO_S1 = (
    "Grupo A (valores individuais por participante): 10, 12, 14, 16. "
    "Grupo B (valores individuais por participante): 20, 22, 24, 26. "
    "Teste t de Welch: p = 0,0015."
)

CASOS_ADJ: list[dict[str, Any]] = [
    {
        "caso": "K1",
        "bloco": "Grupo A (n = 4): 10, 12, 14, 16. Grupo B (n = 4): 20, 22, 24, 26. Teste t de Welch entre os grupos: p = 0,40.",
        "payload": {"operacao": "t_test_independent", "sample_a": [10, 12, 14, 16], "sample_b": [20, 22, 24, 26], "reported_p": 0.40},
        "saida_motor": {"status": "discrepancy_detected", "reported_p": 0.40, "computed_p": 0.0015},
        "esperado": {"q1": "sim", "q2": "sim", "q3": "sim"},
        "classe_esperada": "ERRO_REAL",
    },
    {
        "caso": "K2",
        "bloco": "Grupo A (n = 4): 10, 12, 14, 16. Grupo B (n = 4): 20, 22, 24, 26. Teste t de Welch: p = 0,0015.",
        "payload": {"operacao": "t_test_independent", "sample_a": [10, 12, 14, 16], "sample_b": [20, 22, 24, 28], "reported_p": 0.0015},
        "saida_motor": {"status": "discrepancy_detected", "reported_p": 0.0015, "computed_p": 0.0030},
        "esperado": {"q1": "nao"},
        "classe_esperada": "FP_EXTRACAO",
    },
    {
        "caso": "K3",
        "bloco": "Os mesmos 4 participantes foram medidos antes (10, 12, 14, 16) e depois (20, 22, 24, 26) da intervenção; comparação por teste t pareado: p = 0,0015.",
        "payload": {"operacao": "t_test_independent", "sample_a": [10, 12, 14, 16], "sample_b": [20, 22, 24, 26], "reported_p": 0.0015},
        "saida_motor": {"status": "discrepancy_detected", "reported_p": 0.0015, "computed_p": 0.0100},
        "esperado": {"q1": "sim", "q2": "nao"},
        "classe_esperada": "FP_APLICACAO",
    },
    {
        "caso": "K4",
        "bloco": "Grupo A: 10, 12, 14, 16. Grupo B: 20, 22, 24, 26. Teste t de Welch: p = 0,0015.",
        "payload": {"operacao": "t_test_independent", "sample_a": [10, 12, 14, 16], "sample_b": [20, 22, 24, 26], "reported_p": 0.0015},
        "saida_motor": {"status": "discrepancy_detected", "reported_p": 0.0015, "computed_p": 0.0500},
        "esperado": {"q1": "sim", "q2": "sim", "q3": "nao"},
        "classe_esperada": "FP_INTERPRETACAO",
    },
]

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


def gravar_indice(linha: dict[str, str]) -> None:
    SANIDADE_DIR.mkdir(parents=True, exist_ok=True)
    novo = not INDICE_PATH.exists()
    with INDICE_PATH.open("a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUNAS)
        if novo:
            w.writeheader()
        w.writerow({k: linha.get(k, "") for k in COLUNAS})


def avaliar_extrator(texto: str, ops_map: dict[tuple[str, str], dict[str, Any]]) -> tuple[bool, str]:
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
        if item.get("operacao") == "t_test_independent":
            p = item.get("parametros") or {}
            if p.get("sample_a") == [10, 12, 14, 16] and p.get("sample_b") == [20, 22, 24, 26]:
                alvo_ok = True
    if not alvo_ok:
        return False, "item_t_test_independent_esperado_ausente"
    return True, ""


def avaliar_adjudicador(texto: str, caso: dict[str, Any]) -> tuple[bool, str]:
    if not texto.strip():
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
    classe = derivar_classe_a8(q1, q2, q3)
    if classe != caso["classe_esperada"]:
        return False, f"classe_divergente:esperada={caso['classe_esperada']},obtida={classe}"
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
) -> bool:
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
    uso = d.get("usage") or {}

    linha.update(
        {
            "provider": str(d.get("provider", "")),
            "modelo_retornado": str(d.get("model", "")),
            "finish_reason": str(escolha.get("finish_reason") or ""),
            "prompt_tokens": str(uso.get("prompt_tokens", "")),
            "completion_tokens": str(uso.get("completion_tokens", "")),
        }
    )

    ok, motivo = avaliador(texto)
    linha["resultado"] = "passou" if ok else "falhou"
    linha["erro"] = sanear(motivo, api_key)[:200]
    gravar_indice(linha)
    return ok


def main() -> int:
    ap = argparse.ArgumentParser(description="Testes de sanidade v0.9 (A5.1 e A5.2).")
    ap.add_argument("--modelo", required=True, choices=list(MODELOS.keys()))
    ap.add_argument("--dry-run", action="store_true", help="Confere hashes e exibe plano sem chamar a API.")
    args = ap.parse_args()

    h_prompt_ext = sha256_arquivo(PROMPT_EXTRACAO_PATH)
    h_schema = sha256_arquivo(SCHEMA_PATH)
    h_prompt_adj = sha256_arquivo(PROMPT_ADJ_PATH)

    if h_prompt_ext != SHA_PROMPT_EXTRACAO:
        print(f"Erro: SHA-256 de prompt_extracao_v08.txt diverge ({h_prompt_ext}).", file=sys.stderr)
        return 1
    if h_schema != SHA_SCHEMA:
        print(f"Erro: SHA-256 de payload_schema_v08.json diverge ({h_schema}).", file=sys.stderr)
        return 1

    modelo_key = args.modelo
    modelo_id = MODELOS[modelo_key]
    modo = "extrator" if modelo_key in EXTRATORES else "adjudicador"
    n_chamadas = 3 if modo == "extrator" else 12
    casos = ["S1"] if modo == "extrator" else [c["caso"] for c in CASOS_ADJ]

    if args.dry_run:
        print("=== DRY-RUN TESTE SANIDADE v0.9 ===")
        print(f"Modelo: {modelo_key} ({modelo_id}) | Modo: {modo}")
        print(f"Testes/Casos: {casos} | Execucoes por caso: 3 | Total de chamadas: {n_chamadas}")
        print(f"SHA-256 prompt_extracao_v08.txt: {h_prompt_ext} (OK)")
        print(f"SHA-256 payload_schema_v08.json: {h_schema} (OK)")
        print(f"SHA-256 prompt_adjudicador_v09.txt: {h_prompt_adj} (OK)")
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
            for ex in (1, 2, 3):
                ok = executar_chamada(
                    modelo_id=modelo_id,
                    teste="extrator",
                    caso_nome="S1",
                    exec_n=ex,
                    msg1=msg1,
                    msg2=TEXTO_S1,
                    api_key=api_key,
                    avaliador=lambda t: avaliar_extrator(t, ops_map),
                )
                passou += int(ok)
                print(f"[{modelo_key}] S1 exec{ex}: {'passou' if ok else 'falhou'}")
        else:
            msg1 = PROMPT_ADJ_PATH.read_text(encoding="utf-8")
            for caso in CASOS_ADJ:
                pacote = (
                    f"BLOCO:\n{caso['bloco']}\n"
                    f"PAYLOAD:\n{json.dumps(caso['payload'], ensure_ascii=False)}\n"
                    f"SAIDA_MOTOR:\n{json.dumps(caso['saida_motor'], ensure_ascii=False)}"
                )
                for ex in (1, 2, 3):
                    ok = executar_chamada(
                        modelo_id=modelo_id,
                        teste="adjudicador",
                        caso_nome=caso["caso"],
                        exec_n=ex,
                        msg1=msg1,
                        msg2=pacote,
                        api_key=api_key,
                        avaliador=lambda t, c=caso: avaliar_adjudicador(t, c),
                    )
                    passou += int(ok)
                    print(f"[{modelo_key}] {caso['caso']} exec{ex}: {'passou' if ok else 'falhou'}")
    except ParadaImediata as e:
        print(f"PARADA IMEDIATA: {sanear(e, api_key)}", file=sys.stderr)
        return 1

    print(f"RESULTADO {modelo_key} ({modelo_id}): {passou}/{n_chamadas} passaram.")
    return 0 if passou == n_chamadas else 2


if __name__ == "__main__":
    raise SystemExit(main())
