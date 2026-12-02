#!/usr/bin/env python3
"""
Reexecução única de CTL25_exec3 (Opção B) via OpenRouter, preservando:
- saidas_openrouter/CTL25_exec3_truncado.txt (renomeado do truncado original)
- saidas_openrouter/indice_execucoes_api.csv (NÃO alterado)
Grava a nova saída em saidas_openrouter/CTL25_exec3.txt e os metadados em
saidas_openrouter/log_reexecucao_CTL25_exec3.txt (sem texto de resposta).
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent
SAIDAS_DIR = BASE_DIR / "saidas_openrouter"
PROMPT_PATH = BASE_DIR / "prompt_skill_v07.txt"
DOC_PATH = BASE_DIR / "controles_v05" / "CTL25.txt"
ORIG_PATH = SAIDAS_DIR / "CTL25_exec3.txt"
TRUNC_PATH = SAIDAS_DIR / "CTL25_exec3_truncado.txt"
LOG_PATH = SAIDAS_DIR / "log_reexecucao_CTL25_exec3.txt"

EXPECTED_TRUNC_SHA = "4140def138f13a2b067f34f932de90c8e4fcb2a9eede9bcb170386a272728af1"
BASE_URL = "https://openrouter.ai/api/v1/chat/completions"
MODEL = "openai/gpt-oss-120b"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    api_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not api_key:
        print("Erro: variável de ambiente OPENROUTER_API_KEY não definida.", file=sys.stderr)
        return 1

    if not TRUNC_PATH.exists():
        if not ORIG_PATH.exists():
            print("Erro: nem CTL25_exec3.txt nem CTL25_exec3_truncado.txt encontrados.", file=sys.stderr)
            return 1
        orig_sha = sha256_file(ORIG_PATH)
        if orig_sha != EXPECTED_TRUNC_SHA:
            print(f"Erro: SHA-256 de CTL25_exec3.txt ({orig_sha}) difere do truncado esperado.", file=sys.stderr)
            return 1
        ORIG_PATH.rename(TRUNC_PATH)
        print(f"Renomeado: CTL25_exec3.txt -> CTL25_exec3_truncado.txt (sha256={orig_sha})")
    else:
        print(f"Já existe: CTL25_exec3_truncado.txt (sha256={sha256_file(TRUNC_PATH)})")

    prompt_text = PROMPT_PATH.read_text(encoding="utf-8")
    doc_text = DOC_PATH.read_text(encoding="utf-8")

    payload = {
        "model": MODEL,
        "messages": [
            {"role": "user", "content": prompt_text},
            {"role": "user", "content": doc_text},
        ],
    }
    req = urllib.request.Request(
        BASE_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
            "User-Agent": "piloto-especificidade/1.0",
        },
        method="POST",
    )

    now_iso = dt.datetime.now().astimezone().isoformat(timespec="seconds")
    print(f"[RUN] Reexecutando CTL25 exec 3 ({len(doc_text)} chars)...", flush=True)
    try:
        with urllib.request.urlopen(req, timeout=300) as resp:
            raw = resp.read().decode("utf-8")
            data = json.loads(raw)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        print(f"FALHA HTTP {e.code}: {body}", file=sys.stderr)
        return 1

    choice = data["choices"][0]
    content = choice["message"].get("content") or ""
    finish_reason = choice.get("finish_reason", "")
    model_ret = data.get("model", "")
    provider = data.get("provider", "nao_informado_pela_api")
    usage = data.get("usage") or {}

    ORIG_PATH.write_text(content, encoding="utf-8")
    new_sha = sha256_file(ORIG_PATH)
    trunc_sha = sha256_file(TRUNC_PATH)

    log_lines = [
        f"timestamp: {now_iso}",
        "id: CTL25",
        "exec: 3",
        f"modelo_solicitado: {MODEL}",
        f"modelo_retornado: {model_ret}",
        f"provider: {provider}",
        f"finish_reason: {finish_reason}",
        f"prompt_tokens: {usage.get('prompt_tokens', '')}",
        f"completion_tokens: {usage.get('completion_tokens', '')}",
        f"bytes_saida: {ORIG_PATH.stat().st_size}",
        f"sha256_saida: {new_sha}",
        f"sha256_truncado: {trunc_sha}",
    ]
    LOG_PATH.write_text("\n".join(log_lines) + "\n", encoding="utf-8")

    print("=== LOG (sem texto de resposta) ===")
    for line in log_lines:
        print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
