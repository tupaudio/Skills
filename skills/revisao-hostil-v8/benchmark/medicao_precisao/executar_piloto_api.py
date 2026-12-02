#!/usr/bin/env python3
"""
Executor automatizado via API (OpenAI ou provedor compatível) para o piloto de especificidade.
- Lê os 20 controles na ordem fixa de manifesto_piloto_v05.csv (ignora reserva C31).
- Lê o prompt exato de prompt_skill_v07.txt.
- Executa 3 chamadas independentes por documento (sem histórico/memória).
- Salva cada saída bruta em <output-dir>/<id>_exec<n>.txt e registra metadados + SHA-256 no CSV.

Uso básico (PowerShell):
  $env:OPENAI_API_KEY = "sk-..."
  python executar_piloto_api.py --model gpt-4.1 --dry-run
  python executar_piloto_api.py --model gpt-4.1 --only CTL21 --runs 1
  python executar_piloto_api.py --model gpt-4.1
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent
MANIFESTO_PATH = BASE_DIR / "manifesto_piloto_v05.csv"
PROMPT_PATH = BASE_DIR / "prompt_skill_v07.txt"
CONTROLES_DIR = BASE_DIR / "controles_v05"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_controls(manifesto_path: Path) -> list[str]:
    ids: list[str] = []
    with manifesto_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if row.get("conjunto", "").strip() == "piloto_controle":
                ids.append(row["id"].strip())
    return ids


def call_chat_api(
    *,
    base_url: str,
    api_key: str,
    model: str,
    prompt_text: str,
    doc_text: str,
    prompt_role: str,
    temperature: float | None,
    max_tokens: int | None,
    timeout: int,
    max_retries: int,
) -> dict:
    url = base_url.rstrip("/") + "/chat/completions"
    messages = [
        {"role": prompt_role, "content": prompt_text},
        {"role": "user", "content": doc_text},
    ]
    payload: dict = {
        "model": model,
        "messages": messages,
    }
    if temperature is not None:
        payload["temperature"] = temperature
    if max_tokens is not None:
        payload["max_tokens"] = max_tokens

    data = json.dumps(payload).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
        "User-Agent": "piloto-especificidade/1.0",
    }

    last_err: Exception | None = None
    for attempt in range(1, max_retries + 1):
        req = urllib.request.Request(url, data=data, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw)
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="replace")
            # Erros de contexto ou requisição inválida não devem ser retentados
            if e.code in (400, 401, 403, 404, 413, 422):
                raise RuntimeError(f"HTTP {e.code}: {err_body}") from e
            last_err = RuntimeError(f"HTTP {e.code}: {err_body}")
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
            last_err = e

        if attempt < max_retries:
            wait = min(60, 2**attempt)
            print(f"  [retry {attempt}/{max_retries}] aguardando {wait}s...", file=sys.stderr)
            time.sleep(wait)

    raise RuntimeError(f"Falha após {max_retries} tentativas: {last_err}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Executa o piloto de especificidade via API.")
    parser.add_argument("--model", required=True, help="ID exato do modelo na API (ex.: gpt-4.1, openai/gpt-oss-120b)")
    parser.add_argument("--base-url", default="https://api.openai.com/v1", help="Base URL compatível com OpenAI API")
    parser.add_argument("--api-key-env", default="OPENAI_API_KEY", help="Nome da variável de ambiente com a chave")
    parser.add_argument("--prompt-role", choices=("user", "system"), default="user", help="Papel da 1ª mensagem (padrão: user)")
    parser.add_argument("--temperature", type=float, default=None, help="Temperatura fixa (omita se o modelo não aceitar)")
    parser.add_argument("--max-tokens", type=int, default=None, help="Limite opcional de tokens de saída")
    parser.add_argument("--runs", type=int, default=3, help="Execuções por documento (padrão: 3)")
    parser.add_argument("--output-dir", default="saidas_api", help="Subpasta de saída em benchmark/medicao_precisao/")
    parser.add_argument("--only", nargs="*", help="Rodar apenas estes IDs (ex.: --only CTL21)")
    parser.add_argument("--delay", type=float, default=1.0, help="Pausa em segundos entre chamadas (padrão: 1.0)")
    parser.add_argument("--timeout", type=int, default=300, help="Timeout HTTP em segundos (padrão: 300)")
    parser.add_argument("--retries", type=int, default=4, help="Máximo de tentativas em 429/5xx (padrão: 4)")
    parser.add_argument("--overwrite", action="store_true", help="Sobrescreve arquivos de saída já existentes")
    parser.add_argument("--dry-run", action="store_true", help="Mostra o plano sem chamar a API")
    args = parser.parse_args()

    if not MANIFESTO_PATH.exists():
        print(f"Erro: manifesto não encontrado em {MANIFESTO_PATH}", file=sys.stderr)
        return 1
    if not PROMPT_PATH.exists():
        print(f"Erro: prompt não encontrado em {PROMPT_PATH}", file=sys.stderr)
        return 1

    controls = load_controls(MANIFESTO_PATH)
    if args.only:
        wanted = set(args.only)
        controls = [c for c in controls if c in wanted]
        missing = wanted - set(controls)
        if missing:
            print(f"Erro: IDs não encontrados no manifesto (piloto_controle): {sorted(missing)}", file=sys.stderr)
            return 1

    prompt_text = PROMPT_PATH.read_text(encoding="utf-8")
    prompt_sha = sha256_file(PROMPT_PATH)
    out_dir = BASE_DIR / args.output_dir
    csv_path = out_dir / "indice_execucoes_api.csv"

    print(f"Prompt: {PROMPT_PATH.name} ({len(prompt_text)} chars, sha256={prompt_sha[:12]}...)")
    print(f"Modelo: {args.model} | Base URL: {args.base_url} | Controles: {len(controls)} | Runs: {args.runs}")

    if args.dry_run:
        for cid in controls:
            doc_path = CONTROLES_DIR / f"{cid}.txt"
            size = doc_path.stat().st_size if doc_path.exists() else -1
            for r in range(1, args.runs + 1):
                print(f"  [DRY-RUN] {cid}_exec{r}.txt <- {doc_path.name} ({size} bytes)")
        return 0

    api_key = os.environ.get(args.api_key_env, "").strip()
    if not api_key:
        print(f"Erro: variável de ambiente {args.api_key_env} não definida.", file=sys.stderr)
        return 1

    out_dir.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "id",
        "exec",
        "data",
        "modelo_solicitado",
        "modelo_retornado",
        "base_url",
        "modo_entrada",
        "configuracao",
        "prompt_tokens",
        "completion_tokens",
        "finish_reason",
        "sha256_saida",
        "observacoes",
    ]
    write_header = not csv_path.exists()

    config_str = (
        f"prompt_role={args.prompt_role};"
        f"temperature={args.temperature};"
        f"max_tokens={args.max_tokens};"
        f"prompt_sha256={prompt_sha}"
    )

    with csv_path.open("a", encoding="utf-8", newline="") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=fieldnames)
        if write_header:
            writer.writeheader()

        for cid in controls:
            doc_path = CONTROLES_DIR / f"{cid}.txt"
            if not doc_path.exists():
                print(f"ERRO: arquivo ausente {doc_path}", file=sys.stderr)
                return 1
            doc_text = doc_path.read_text(encoding="utf-8")

            for run_idx in range(1, args.runs + 1):
                out_file = out_dir / f"{cid}_exec{run_idx}.txt"
                if out_file.exists() and out_file.stat().st_size > 0 and not args.overwrite:
                    print(f"[SKIP] {out_file.name} já existe.")
                    continue

                now_iso = dt.datetime.now().astimezone().isoformat(timespec="seconds")
                print(f"[RUN] {cid} exec {run_idx}/{args.runs} ({len(doc_text)} chars)...", flush=True)

                try:
                    resp = call_chat_api(
                        base_url=args.base_url,
                        api_key=api_key,
                        model=args.model,
                        prompt_text=prompt_text,
                        doc_text=doc_text,
                        prompt_role=args.prompt_role,
                        temperature=args.temperature,
                        max_tokens=args.max_tokens,
                        timeout=args.timeout,
                        max_retries=args.retries,
                    )
                    choice = resp["choices"][0]
                    content = choice["message"].get("content") or ""
                    finish_reason = choice.get("finish_reason", "")
                    usage = resp.get("usage") or {}
                    model_ret = resp.get("model", "")

                    out_file.write_text(content, encoding="utf-8")
                    out_sha = sha256_file(out_file)
                    obs = "truncado_finish_reason_length" if finish_reason == "length" else ""

                    writer.writerow(
                        {
                            "id": cid,
                            "exec": run_idx,
                            "data": now_iso,
                            "modelo_solicitado": args.model,
                            "modelo_retornado": model_ret,
                            "base_url": args.base_url,
                            "modo_entrada": "api_mensagens",
                            "configuracao": config_str,
                            "prompt_tokens": usage.get("prompt_tokens", ""),
                            "completion_tokens": usage.get("completion_tokens", ""),
                            "finish_reason": finish_reason,
                            "sha256_saida": out_sha,
                            "observacoes": obs,
                        }
                    )
                    csv_file.flush()
                    print(f"  OK -> {out_file.name} (finish={finish_reason}, sha256={out_sha[:12]}...)")
                except Exception as exc:
                    writer.writerow(
                        {
                            "id": cid,
                            "exec": run_idx,
                            "data": now_iso,
                            "modelo_solicitado": args.model,
                            "modelo_retornado": "",
                            "base_url": args.base_url,
                            "modo_entrada": "api_mensagens",
                            "configuracao": config_str,
                            "prompt_tokens": "",
                            "completion_tokens": "",
                            "finish_reason": "error",
                            "sha256_saida": "",
                            "observacoes": f"falha_execucao: {exc}",
                        }
                    )
                    csv_file.flush()
                    print(f"  FALHA -> {cid}_exec{run_idx}: {exc}", file=sys.stderr)

                if args.delay > 0:
                    time.sleep(args.delay)

    print(f"Concluído. Índice salvo em: {csv_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
