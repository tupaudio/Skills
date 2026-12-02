#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
executar_lote_v10C3.py
Execução única do lote congelado lote_v10C3.csv (175 casos, 7 operações)
pelas funções públicas de scripts/engines/ com parâmetros padrão.
Sem eval, sem exec, sem alteração de tolerâncias.
"""

from __future__ import annotations

import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
import scipy

BASE_DIR = Path(__file__).resolve().parent
SKILL_ROOT = BASE_DIR.parent.parent
if str(SKILL_ROOT) not in sys.path:
    sys.path.insert(0, str(SKILL_ROOT))
if str(SKILL_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(SKILL_ROOT / "scripts"))

from scripts.engines.motor_consistencia_cruzada import check_quantity_consistency  # noqa: E402
from scripts.engines.motor_dados import sample_vs_reported  # noqa: E402
from scripts.engines.motor_estatistico import t_test_independent, t_test_paired  # noqa: E402
from scripts.engines.motor_incerteza import propagate_gum  # noqa: E402
from scripts.engines.motor_matematico import MathematicalFirewall  # noqa: E402

LOTE_PATH = BASE_DIR / "lote_v10C3.csv"
EXPECTED_LOTE_SHA = "bdb8681e2b1ed6b806c4208a8423d946abd1cf09b042804b6680416534f3751c"
OUT_CSV = BASE_DIR / "resultado_lote_v10C3.csv"
OUT_RESUMO = BASE_DIR / "resumo_lote_v10C3.txt"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def run_case(operacao: str, d: dict[str, Any]) -> tuple[str, str, str, str]:
    """Retorna (status_motor, discrepancia_detectada, valor_motor, observacao)."""
    if operacao == "t_test_independent":
        res = t_test_independent(
            d["sample_a"],
            d["sample_b"],
            equal_var=d.get("equal_var", False),
            reported_p=d.get("reported_p"),
        )
        st = str(res.get("status", ""))
        disc = "sim" if st == "discrepancy_detected" else "nao"
        return st, disc, f"{res.get('p_value', '')}", ""

    if operacao == "t_test_paired":
        res = t_test_paired(
            d["sample_a"],
            d["sample_b"],
            reported_p=d.get("reported_p"),
        )
        st = str(res.get("status", ""))
        disc = "sim" if st == "discrepancy_detected" else "nao"
        return st, disc, f"{res.get('p_value', '')}", ""

    if operacao == "plug_in":
        res = MathematicalFirewall.plug_in_check(
            expression=d["expression"],
            substitutions=d.get("substitutions", {}),
            reported_value=d.get("reported_value"),
        )
        st = str(res.get("status", ""))
        disc = "sim" if st == "discrepancy_detected" else "nao"
        return st, disc, f"{res.get('calculated_value', '')}", ""

    if operacao == "formula":
        res = MathematicalFirewall.check_formula(
            d["lhs"],
            d["rhs"],
            d.get("substitutions"),
        )
        st = str(res.get("status", ""))
        disc = "sim" if st == "discrepancy_detected" else "nao"
        nc = res.get("numeric_check") or {}
        return st, disc, f"{nc.get('residual', '')}", ""

    if operacao == "propagate_gum":
        res = propagate_gum(
            d["expression"],
            d["variables"],
            coverage_factor_k=d.get("coverage_factor_k", 2.0),
            reported_uncertainty=d.get("reported_uncertainty"),
        )
        st = str(res.get("status", ""))
        disc = "sim" if st == "discrepancy_detected" else "nao"
        return st, disc, f"{res.get('u_combined', '')}", ""

    if operacao == "check_quantity_consistency":
        res = check_quantity_consistency(
            d["quantity_id"],
            d["observations"],
        )
        st = str(res.get("status", ""))
        divs = res.get("divergences") or []
        disc = "sim" if (st == "discrepancy_detected" or len(divs) > 0) else "nao"
        if divs:
            d0 = divs[0]
            rel_mot = abs(float(d0["divergent_value"]) - float(d0["anchor_value"])) / abs(float(d0["anchor_value"]))
            val_str = f"{rel_mot:.12g}"
        else:
            val_str = "0"
        return st, disc, val_str, f"divergences={len(divs)}"

    if operacao == "sample_vs_reported":
        res = sample_vs_reported(
            d["values"],
            d["reported"],
        )
        st = str(res.get("status", ""))
        disc = "sim" if st == "discrepancy_detected" else "nao"
        calc = res.get("calculated") or {}
        return st, disc, f"{calc.get('mean', '')}", f"std={calc.get('std', '')}"

    raise ValueError(f"Operação não suportada: {operacao}")


def main() -> int:
    actual_sha = sha256_file(LOTE_PATH)
    if actual_sha != EXPECTED_LOTE_SHA:
        print(f"Erro: SHA-256 de lote_v10C3.csv diverge ({actual_sha}).", file=sys.stderr)
        return 1

    with LOTE_PATH.open("r", encoding="utf-8", newline="") as f:
        lote_rows = list(csv.DictReader(f))

    out_rows: list[dict[str, str]] = []
    counts: dict[tuple[str, str], Counter] = {}
    total_erros = 0

    for row in lote_rows:
        op = row["operacao"]
        tipo = row["tipo"]
        key = (op, tipo)
        if key not in counts:
            counts[key] = Counter()
        counts[key]["total"] += 1

        try:
            d = json.loads(row["entrada_json"])
            st, disc, val_mot, obs = run_case(op, d)
        except Exception as exc:
            st = "erro_execucao"
            disc = "erro"
            val_mot = ""
            obs = f"{type(exc).__name__}: {exc}"[:200]
            total_erros += 1

        counts[key][disc] += 1
        out_rows.append(
            {
                "id": row["id"],
                "operacao": op,
                "tipo": tipo,
                "caso": row["caso"],
                "esperado_ref": row["esperado_ref"],
                "status_motor": st,
                "discrepancia_detectada": disc,
                "valor_motor": val_mot,
                "valor_ref": row["valor_ref"],
                "observacao": obs,
            }
        )

    fieldnames = [
        "id",
        "operacao",
        "tipo",
        "caso",
        "esperado_ref",
        "status_motor",
        "discrepancia_detectada",
        "valor_motor",
        "valor_ref",
        "observacao",
    ]
    with OUT_CSV.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(out_rows)

    res_sha = sha256_file(OUT_CSV)
    scr_sha = sha256_file(Path(__file__).resolve())

    lines = [
        f"Resumo execucao lote_v10C3.csv (scipy {scipy.__version__}, numpy {np.__version__})",
        f"Total de casos: {len(out_rows)} | Erros de execucao: {total_erros}",
        f"SHA-256 executar_lote_v10C3.py: {scr_sha}",
        f"SHA-256 resultado_lote_v10C3.csv: {res_sha}",
        "",
        "operacao | tipo | total | sim | nao | erro",
    ]
    for (op, tipo), cnt in counts.items():
        lines.append(f"{op} | {tipo} | {cnt['total']} | {cnt['sim']} | {cnt['nao']} | {cnt['erro']}")

    OUT_RESUMO.write_text("\n".join(lines) + "\n", encoding="utf-8")
    resumo_sha = sha256_file(OUT_RESUMO)

    for ln in lines:
        print(ln)
    print(f"SHA-256 resumo_lote_v10C3.txt: {resumo_sha}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
