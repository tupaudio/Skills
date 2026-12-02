#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
executar_p2_p3_v08.py
Etapas P2 (validação de schema) e P3 (execução determinística dos motores Python)
do piloto v0.8.

Restrições:
- Usa apenas stdlib + módulos de scripts/engines/.
- Sem chamadas de API, sem LLM, sem eval/exec.
- Não interpreta saídas, não gera texto de achado e não agrega por documento.
- Em --dry-run, não lê o conteúdo das extrações, não executa motores e não grava arquivos.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import importlib
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any


BASE_DIR = Path(__file__).resolve().parent
SKILL_ROOT = BASE_DIR.parent.parent
ENGINES_DIR = SKILL_ROOT / "scripts" / "engines"

INDICE_PATH = BASE_DIR / "extracoes_v08" / "indice_extracao_v08.csv"
EXTRACOES_DIR = BASE_DIR / "extracoes_v08"
SCHEMA_PATH = BASE_DIR / "payload_schema_v08.json"
OUT_DIR = BASE_DIR / "saidas_p2_p3_v08"

BLOCO_RE = re.compile(r"^(?:TB|EQ|T|P|F|S)\d+$")
FENCE_RE = re.compile(r"^\s*```(?:json)?\s*\n?(.*?)\n?\s*```\s*$", re.DOTALL | re.IGNORECASE)
TRAILING_COMMA_RE = re.compile(r",\s*([}\]])")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_schema() -> tuple[dict[tuple[str, str], dict[str, Any]], set[str]]:
    raw = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    ops: dict[tuple[str, str], dict[str, Any]] = {}
    motors: set[str] = set()
    for entry in raw.get("operacoes_incluidas", []):
        m = entry["motor"]
        op = entry["operacao"]
        ops[(m, op)] = entry
        motors.add(m)
    return ops, motors


def load_valid_index_rows() -> list[dict[str, str]]:
    with INDICE_PATH.open("r", encoding="utf-8", newline="") as f:
        return [r for r in csv.DictReader(f) if r.get("status", "").strip() == "valido"]


def repair_json_text(raw_text: str) -> tuple[str, bool]:
    """Reparo sintático determinístico (ADENDO v0.8-A item 4):
    remove cercas Markdown e vírgulas finais antes de } ou ].
    """
    text = raw_text.strip()
    m = FENCE_RE.match(text)
    if m:
        text = m.group(1).strip()
    else:
        # Remove cercas se houver texto mínimo ao redor de um bloco ```json ... ```
        inner = re.search(r"```(?:json)?\s*\n(.*?)\n\s*```", text, re.DOTALL | re.IGNORECASE)
        if inner:
            text = inner.group(1).strip()
    repaired = TRAILING_COMMA_RE.sub(r"\1", text)
    return repaired, (repaired != raw_text)


def check_type(value: Any, tipo_spec: str) -> bool:
    t = tipo_spec.strip().lower()
    if t.startswith("string"):
        return isinstance(value, str)
    if t.startswith("boolean"):
        return isinstance(value, bool)
    if t.startswith("integer"):
        return isinstance(value, int) and not isinstance(value, bool)
    if t.startswith("number"):
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if t.startswith("object"):
        return isinstance(value, dict)
    if t.startswith("array[array[number]]"):
        return isinstance(value, list) and all(
            isinstance(row, list) and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in row)
            for row in value
        )
    if t.startswith("array[array[string|integer|null]]"):
        return isinstance(value, list) and all(
            isinstance(row, list) and all(x is None or isinstance(x, (str, int)) and not isinstance(x, bool) for x in row)
            for row in value
        )
    if t.startswith("array[array[string]]"):
        return isinstance(value, list) and all(
            isinstance(row, list) and all(isinstance(x, str) for x in row) for row in value
        )
    if t.startswith("array[number]"):
        return isinstance(value, list) and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in value)
    if t.startswith("array[string|integer]"):
        return isinstance(value, list) and all(isinstance(x, (str, int)) and not isinstance(x, bool) for x in value)
    if t.startswith("array[string]"):
        return isinstance(value, list) and all(isinstance(x, str) for x in value)
    if t.startswith("array[object]"):
        return isinstance(value, list) and all(isinstance(x, dict) for x in value)
    if t.startswith("array"):
        return isinstance(value, list)
    return True


def validate_item(item: Any, ops_map: dict[tuple[str, str], dict[str, Any]]) -> tuple[bool, str]:
    if not isinstance(item, dict):
        return False, "item_nao_objeto"
    motor = item.get("motor")
    operacao = item.get("operacao")
    if not isinstance(motor, str) or not isinstance(operacao, str):
        return False, "motor_ou_operacao_ausente"
    spec = ops_map.get((motor, operacao))
    if spec is None:
        return False, f"operacao_nao_permitida:{motor}.{operacao}"

    bloco = item.get("bloco_origem")
    if not isinstance(bloco, str) or not BLOCO_RE.match(bloco.strip()):
        return False, "bloco_origem_invalido"

    trecho = item.get("trecho_literal")
    if not isinstance(trecho, str) or len(trecho) == 0 or len(trecho) > 200:
        return False, "trecho_literal_invalido"

    params = item.get("parametros")
    if not isinstance(params, dict):
        return False, "parametros_nao_objeto"

    for field, fspec in spec.get("campos_obrigatorios", {}).items():
        if field not in params or params[field] is None:
            return False, f"campo_obrigatorio_ausente:{field}"
        if not check_type(params[field], fspec.get("tipo", "")):
            return False, f"tipo_invalido:{field}"

    return True, ""


def has_discrepancy(envelope: Any) -> bool:
    if not isinstance(envelope, dict):
        return False
    for r in envelope.get("resultados", []) if isinstance(envelope.get("resultados"), list) else []:
        if isinstance(r, dict) and r.get("status") == "discrepancy_detected":
            return True
    for a in envelope.get("achados", []) if isinstance(envelope.get("achados"), list) else []:
        if isinstance(a, dict) and (
            a.get("status") == "discrepancy_detected" or a.get("estado") == "CONFIRMADO"
        ):
            return True
    return False


def call_engine(motor: str, operacao: str, params: dict[str, Any], mod_cache: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
    if motor not in mod_cache:
        mod_cache[motor] = importlib.import_module(f"scripts.engines.{motor}")
    mod = mod_cache[motor]

    if motor in ("motor_consistencia_cruzada", "motor_temporal"):
        payload = dict(params)
    else:
        payload = {"operation": operacao, **params}

    try:
        if hasattr(mod, "run_motor"):
            env = mod.run_motor(payload)
            return env, str(env.get("status", ""))
        if hasattr(mod, "execute_single_operation"):
            res = mod.execute_single_operation(payload)
            env = {"status": res.get("status", "OK"), "resultados": [res], "achados": []}
            return env, str(env["status"])
        return None, "api_motor_indisponivel"
    except Exception as exc:
        return {"error": f"{type(exc).__name__}: {exc}"}, "NAO_VERIFICADO"


def main() -> int:
    ap = argparse.ArgumentParser(description="Etapas P2 (validação) e P3 (motores Python) do piloto v0.8.")
    ap.add_argument("--dry-run", action="store_true", help="Valida estrutura e exibe plano sem ler conteúdo nem executar motores.")
    args = ap.parse_args()

    if not INDICE_PATH.exists():
        print(f"Erro: índice não encontrado: {INDICE_PATH}", file=sys.stderr)
        return 1
    if not SCHEMA_PATH.exists():
        print(f"Erro: schema não encontrado: {SCHEMA_PATH}", file=sys.stderr)
        return 1

    ops_map, motors_needed = load_schema()
    rows = load_valid_index_rows()

    missing_files = []
    missing_engines = [m for m in sorted(motors_needed) if not (ENGINES_DIR / f"{m}.py").exists()]
    by_extrator = Counter()
    reparo_previsto = Counter()

    for r in rows:
        ext = r["extrator"].strip()
        cid = r["id"].strip()
        ex = r["exec"].strip()
        by_extrator[ext] += 1
        if r.get("json_valido", "").strip().lower() == "nao":
            reparo_previsto[ext] += 1
        fpath = EXTRACOES_DIR / ext / f"{cid}_exec{ex}.txt"
        if not fpath.exists():
            missing_files.append(str(fpath))

    if args.dry_run:
        print("=== DRY-RUN P2/P3 v0.8 ===")
        print(f"Indice: {INDICE_PATH.name} | Linhas status=valido: {len(rows)}")
        print(f"Schema: {SCHEMA_PATH.name} | Operacoes permitidas: {len(ops_map)} | Motores: {len(motors_needed)}")
        print(f"Por extrator: {dict(by_extrator)}")
        print(f"Reparo sintatico previsto (json_valido=nao): {dict(reparo_previsto)}")
        print(f"Arquivos de extracao ausentes: {len(missing_files)}")
        print(f"Motores ausentes em scripts/engines/: {missing_engines}")
        print(f"Pasta de saida planejada: {OUT_DIR}")
        return 0 if not missing_files and not missing_engines else 1

    if missing_files or missing_engines:
        print(f"Erro: arquivos ausentes={len(missing_files)}, motores ausentes={missing_engines}", file=sys.stderr)
        return 1

    if str(SKILL_ROOT) not in sys.path:
        sys.path.insert(0, str(SKILL_ROOT))
    if str(SKILL_ROOT / "scripts") not in sys.path:
        sys.path.insert(0, str(SKILL_ROOT / "scripts"))

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    reparos_dir = OUT_DIR / "reparos"
    envelopes_dir = OUT_DIR / "envelopes"
    reparos_dir.mkdir(parents=True, exist_ok=True)
    envelopes_dir.mkdir(parents=True, exist_ok=True)

    p2_rows: list[dict[str, str]] = []
    p3_rows: list[dict[str, str]] = []
    mod_cache: dict[str, Any] = {}
    generated_files: list[Path] = []

    for r in rows:
        ext = r["extrator"].strip()
        cid = r["id"].strip()
        ex = r["exec"].strip()
        fpath = EXTRACOES_DIR / ext / f"{cid}_exec{ex}.txt"
        raw_text = fpath.read_text(encoding="utf-8")

        repaired_flag = "nao"
        parse_text = raw_text
        if r.get("json_valido", "").strip().lower() == "nao":
            parse_text, changed = repair_json_text(raw_text)
            repaired_flag = "sim" if changed else "nao"
            orig_p = reparos_dir / f"{ext}_{cid}_exec{ex}_original.txt"
            rep_p = reparos_dir / f"{ext}_{cid}_exec{ex}_reparado.txt"
            orig_p.write_text(raw_text, encoding="utf-8")
            rep_p.write_text(parse_text, encoding="utf-8")
            generated_files.extend([orig_p, rep_p])

        try:
            parsed = json.loads(parse_text)
        except json.JSONDecodeError as exc:
            p2_rows.append(
                {
                    "id": cid,
                    "extrator": ext,
                    "exec": ex,
                    "status_p2": "schema_invalido",
                    "motivo": f"json_invalido:{exc.msg}",
                    "json_reparado": repaired_flag,
                }
            )
            continue

        if not isinstance(parsed, list):
            p2_rows.append(
                {
                    "id": cid,
                    "extrator": ext,
                    "exec": ex,
                    "status_p2": "schema_invalido",
                    "motivo": "raiz_nao_array",
                    "json_reparado": repaired_flag,
                }
            )
            continue

        if len(parsed) == 0:
            p2_rows.append(
                {
                    "id": cid,
                    "extrator": ext,
                    "exec": ex,
                    "status_p2": "valido_vazio",
                    "motivo": "",
                    "json_reparado": repaired_flag,
                }
            )
            continue

        for idx, item in enumerate(parsed, start=1):
            ok, motivo = validate_item(item, ops_map)
            if not ok:
                p2_rows.append(
                    {
                        "id": cid,
                        "extrator": ext,
                        "exec": ex,
                        "status_p2": "schema_invalido",
                        "motivo": f"item_{idx}:{motivo}",
                        "json_reparado": repaired_flag,
                    }
                )
                continue

            p2_rows.append(
                {
                    "id": cid,
                    "extrator": ext,
                    "exec": ex,
                    "status_p2": "valido",
                    "motivo": f"item_{idx}",
                    "json_reparado": repaired_flag,
                }
            )

            motor = item["motor"]
            operacao = item["operacao"]
            env, status_motor = call_engine(motor, operacao, item["parametros"], mod_cache)

            if status_motor == "NAO_VERIFICADO" or env is None:
                estado_achado = "NAO_VERIFICADO"
            elif has_discrepancy(env):
                estado_achado = "CONFIRMADO"
            else:
                estado_achado = "NAO_CONFIRMADO"

            env_record = {
                "id": cid,
                "extrator": ext,
                "exec": ex,
                "item_index": idx,
                "payload_item": item,
                "envelope_motor": env,
            }
            env_path = envelopes_dir / f"{ext}_{cid}_exec{ex}_item{idx}.json"
            env_bytes = (json.dumps(env_record, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
            env_path.write_bytes(env_bytes)
            generated_files.append(env_path)

            p3_rows.append(
                {
                    "id": cid,
                    "extrator": ext,
                    "exec": ex,
                    "motor": motor,
                    "operacao": operacao,
                    "status_motor": status_motor,
                    "estado_achado": estado_achado,
                    "sha256_saida": sha256_bytes(env_bytes),
                }
            )

    p2_csv = OUT_DIR / "payloads_validados_v08.csv"
    with p2_csv.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["id", "extrator", "exec", "status_p2", "motivo", "json_reparado"])
        w.writeheader()
        w.writerows(p2_rows)
    generated_files.append(p2_csv)

    p3_csv = OUT_DIR / "motores_saida_v08.csv"
    with p3_csv.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(
            f,
            fieldnames=["id", "extrator", "exec", "motor", "operacao", "status_motor", "estado_achado", "sha256_saida"],
        )
        w.writeheader()
        w.writerows(p3_rows)
    generated_files.append(p3_csv)

    sha_manifest = OUT_DIR / "sha256_saidas_p2_p3_v08.txt"
    sha_lines = [f"{p.relative_to(OUT_DIR).as_posix()} : {sha256_file(p)}" for p in sorted(generated_files)]
    sha_manifest.write_text("\n".join(sha_lines) + "\n", encoding="utf-8")

    print(f"P2_LINHAS: {len(p2_rows)} | P3_LINHAS: {len(p3_rows)}")
    print(f"payloads_validados_v08.csv SHA256: {sha256_file(p2_csv)}")
    print(f"motores_saida_v08.csv SHA256: {sha256_file(p3_csv)}")
    print(f"sha256_saidas_p2_p3_v08.txt SHA256: {sha256_file(sha_manifest)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
