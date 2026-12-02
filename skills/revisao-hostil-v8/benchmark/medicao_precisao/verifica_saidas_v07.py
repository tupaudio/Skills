#!/usr/bin/env python3
"""
Verificação de integridade das saídas em saidas_openrouter/ sem exibir conteúdo.
Gera benchmark/medicao_precisao/verificacao_saidas_v07.csv e imprime apenas
totais numéricos e reconciliação de metadados.
"""

from __future__ import annotations

import csv
import hashlib
from collections import Counter
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent
SAIDAS_DIR = BASE_DIR / "saidas_openrouter"
INDICE_PATH = SAIDAS_DIR / "indice_execucoes_api.csv"
MANIFESTO_PATH = BASE_DIR / "manifesto_piloto_v05.csv"
OUT_CSV = BASE_DIR / "verificacao_saidas_v07.csv"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_expected_valid_names() -> set[str]:
    expected: set[str] = set()
    with MANIFESTO_PATH.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            if row.get("conjunto", "").strip() == "piloto_controle":
                cid = row["id"].strip()
                for r in (1, 2, 3):
                    expected.add(f"{cid}_exec{r}.txt")
    return expected


def main() -> int:
    expected_valid = load_expected_valid_names()
    files = sorted(
        p for p in SAIDAS_DIR.iterdir()
        if p.is_file() and p.name != INDICE_PATH.name
    )

    rows_out = []
    valid_count = 0
    trunc_count = 0
    empty_count = 0
    confirmado_valid_sum = 0
    confirmado_valid_files_gt0 = 0
    file_hashes_openrouter: dict[str, str] = {}

    for p in files:
        size = p.stat().st_size
        h = sha256_file(p)
        file_hashes_openrouter[p.name] = h
        text = p.read_text(encoding="utf-8", errors="replace")
        conf_count = text.count("CONFIRMADO")
        vazio = size == 0
        if vazio:
            empty_count += 1

        if p.name == "CTL25_exec3_truncado.txt":
            status = "truncado_excluido"
            trunc_count += 1
        elif p.name in expected_valid:
            status = "valido"
            valid_count += 1
            confirmado_valid_sum += conf_count
            if conf_count > 0:
                confirmado_valid_files_gt0 += 1
        else:
            status = "inesperado"

        rows_out.append(
            {
                "arquivo": p.name,
                "status": status,
                "bytes": size,
                "vazio": "sim" if vazio else "nao",
                "ocorrencias_CONFIRMADO": conf_count,
                "sha256": h,
            }
        )

    with OUT_CSV.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["arquivo", "status", "bytes", "vazio", "ocorrencias_CONFIRMADO", "sha256"],
        )
        writer.writeheader()
        writer.writerows(rows_out)

    # Passo 4: reconciliação com indice_execucoes_api.csv
    with INDICE_PATH.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames or []
        idx_rows = list(reader)

    finish_counts = Counter(r.get("finish_reason", "") for r in idx_rows)
    status_counts = Counter()
    idx_by_key: dict[str, list[dict]] = {}
    for r in idx_rows:
        fname = f"{r.get('id', '').strip()}_exec{r.get('exec', '').strip()}.txt"
        idx_by_key.setdefault(fname, []).append(r)
        fr = r.get("finish_reason", "").strip()
        obs = r.get("observacoes", "").strip()
        if fr == "error":
            status_counts["falha_rede_ou_erro"] += 1
        elif fr == "length":
            status_counts["truncado_length"] += 1
        elif fr == "stop":
            status_counts["valida_stop"] += 1
        else:
            status_counts[f"outro:{fr}"] += 1

    valid_files_present = {r["arquivo"] for r in rows_out if r["status"] == "valido"}
    missing_valid_files = sorted(expected_valid - valid_files_present)
    valid_without_idx = sorted(f for f in valid_files_present if f not in idx_by_key)
    idx_without_file = sorted(
        f for f, rs in idx_by_key.items()
        if f not in file_hashes_openrouter and any(r.get("finish_reason") != "error" for r in rs)
    )
    dup_keys = {f: len(rs) for f, rs in idx_by_key.items() if len(rs) > 1}

    ctl25_3_rows = idx_by_key.get("CTL25_exec3.txt", [])
    has_provider_col = "provider" in fieldnames

    # Passo 5: contar arquivos em saidas_api/ e saidas_groq/ e checar sobreposição de hashes
    def inspect_other(dirname: str) -> tuple[int, list[str]]:
        d = BASE_DIR / dirname
        if not d.exists():
            return 0, []
        other_files = [p for p in d.iterdir() if p.is_file()]
        openrouter_hash_set = set(file_hashes_openrouter.values())
        overlaps = []
        for p in other_files:
            if p.name == INDICE_PATH.name:
                continue
            if sha256_file(p) in openrouter_hash_set:
                overlaps.append(p.name)
        return len(other_files), overlaps

    api_count, api_overlaps = inspect_other("saidas_api")
    groq_count, groq_overlaps = inspect_other("saidas_groq")

    print(f"OUT_CSV_SHA256: {sha256_file(OUT_CSV)}")
    print(f"INDICE_SHA256: {sha256_file(INDICE_PATH)}")
    print(f"VALIDOS: {valid_count} | TRUNCADO_EXCLUIDO: {trunc_count} | VAZIOS: {empty_count}")
    print(f"CONFIRMADO_SOMA_VALIDOS: {confirmado_valid_sum} | ARQUIVOS_VALIDOS_COM_CONFIRMADO: {confirmado_valid_files_gt0}")
    print(f"MISSING_VALID_FILES: {missing_valid_files}")
    print(f"INDICE_TOTAL_LINHAS: {len(idx_rows)} | COLUNA_PROVIDER_EXISTE: {has_provider_col}")
    print(f"FINISH_COUNTS: {dict(finish_counts)}")
    print(f"STATUS_COUNTS: {dict(status_counts)}")
    print(f"VALID_WITHOUT_IDX: {valid_without_idx}")
    print(f"IDX_WITHOUT_FILE_NON_ERROR: {idx_without_file}")
    print(f"DUP_KEYS: {dup_keys}")
    print("CTL25_exec3_ROWS:")
    for r in ctl25_3_rows:
        print(
            f"  finish_reason={r.get('finish_reason')} | modelo={r.get('modelo_retornado')} "
            f"| provider={r.get('provider', 'N/A')} | obs={r.get('observacoes')} | sha={r.get('sha256_saida')}"
        )
    print(f"SAIDAS_API_FILES: {api_count} | OVERLAPS_HASH: {api_overlaps}")
    print(f"SAIDAS_GROQ_FILES: {groq_count} | OVERLAPS_HASH: {groq_overlaps}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
