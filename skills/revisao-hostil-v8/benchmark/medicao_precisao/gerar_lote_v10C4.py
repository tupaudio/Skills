#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gerar_lote_v10C.py
Gera o lote pré-registrado da Camada C (v0.10-C2):
- 7 operações x (20 negativos + 5 positivos) = 175 casos.
- Semente fixa: 20261202.
- Referências independentes usando apenas stdlib, numpy e scipy.stats.
- NÃO importa scripts/engines e NÃO executa nenhuma função de motor.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import scipy
from scipy import stats


SEED = 20261202
N_NEG = 20
N_POS = 5
BASE_DIR = Path(__file__).resolve().parent
OUT_CSV = BASE_DIR / "lote_v10C4.csv"


def sha256_str(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def round_sig(x: float, sig: int = 3) -> float:
    if x == 0.0:
        return 0.0
    return round(x, sig - 1 - int(math.floor(math.log10(abs(x)))))


def make_row(
    idx: int,
    operacao: str,
    tipo: str,
    caso: str,
    entrada: dict[str, Any],
    valor_reportado: Any,
    valor_ref: float,
) -> dict[str, str]:
    esperado_ref = "sem_discrepancia" if tipo == "negativo" else "discrepancia"
    entrada_json = json.dumps(entrada, ensure_ascii=False, separators=(",", ":"))
    val_rep_str = json.dumps(valor_reportado, ensure_ascii=False) if isinstance(valor_reportado, (dict, list)) else f"{valor_reportado}"
    val_ref_str = f"{valor_ref:.12g}"
    cid = f"C{idx:03d}"
    raw_line = "|".join([cid, operacao, tipo, caso, entrada_json, val_rep_str, esperado_ref, val_ref_str])
    return {
        "id": cid,
        "operacao": operacao,
        "tipo": tipo,
        "caso": caso,
        "entrada_json": entrada_json,
        "valor_reportado": val_rep_str,
        "esperado_ref": esperado_ref,
        "valor_ref": val_ref_str,
        "sha256_linha": sha256_str(raw_line),
    }


def main() -> int:
    rng = np.random.default_rng(SEED)
    rows: list[dict[str, str]] = []
    idx = 0

    # 1. t_test_independent (Welch)
    for tipo, count in (("negativo", N_NEG), ("positivo", N_POS)):
        for k in range(1, count + 1):
            idx += 1
            n_a = int(rng.integers(8, 20))
            n_b = int(rng.integers(8, 20))
            mu_a = float(rng.uniform(10.0, 50.0))
            delta = float(rng.uniform(-5.0, 5.0))
            a = np.round(rng.normal(mu_a, 4.0, size=n_a), 3).tolist()
            b = np.round(rng.normal(mu_a + delta, 4.5, size=n_b), 3).tolist()
            p_ref = float(stats.ttest_ind(a, b, equal_var=False).pvalue)
            if tipo == "negativo":
                rep_p = round(p_ref, 3)
                assert abs(rep_p - p_ref) <= 0.01, f"Negativo violou tolerância: {rep_p} vs {p_ref}"
            else:
                rep_p = min(1.0, round(p_ref + 0.05, 4)) if p_ref <= 0.90 else max(0.0, round(p_ref - 0.05, 4))
                assert abs(rep_p - p_ref) > 0.01, f"Positivo não violou tolerância: {rep_p} vs {p_ref}"
            entrada = {"operation": "t_test_independent", "sample_a": a, "sample_b": b, "equal_var": False, "reported_p": rep_p}
            rows.append(make_row(idx, "t_test_independent", tipo, f"TTI_{tipo[:3].upper()}_{k:02d}", entrada, rep_p, p_ref))

    # 2. t_test_paired
    for tipo, count in (("negativo", N_NEG), ("positivo", N_POS)):
        for k in range(1, count + 1):
            idx += 1
            n = int(rng.integers(8, 20))
            base = rng.normal(30.0, 6.0, size=n)
            diff = rng.normal(float(rng.uniform(-3.0, 3.0)), 2.5, size=n)
            a = np.round(base, 3).tolist()
            b = np.round(base + diff, 3).tolist()
            p_ref = float(stats.ttest_rel(a, b).pvalue)
            if tipo == "negativo":
                rep_p = round(p_ref, 3)
                assert abs(rep_p - p_ref) <= 0.01
            else:
                rep_p = min(1.0, round(p_ref + 0.05, 4)) if p_ref <= 0.90 else max(0.0, round(p_ref - 0.05, 4))
                assert abs(rep_p - p_ref) > 0.01
            entrada = {"operation": "t_test_paired", "sample_a": a, "sample_b": b, "reported_p": rep_p}
            rows.append(make_row(idx, "t_test_paired", tipo, f"TTP_{tipo[:3].upper()}_{k:02d}", entrada, rep_p, p_ref))

    # 3. plug_in
    for tipo, count in (("negativo", N_NEG), ("positivo", N_POS)):
        for k in range(1, count + 1):
            idx += 1
            c1 = int(rng.integers(2, 9))
            c2 = int(rng.integers(1, 9))
            x_val = round(float(rng.uniform(2.0, 15.0)), 2)
            y_val = round(float(rng.uniform(2.0, 15.0)), 2)
            expr = f"{c1}*x + {c2}*y"
            v_ref = float(c1 * x_val + c2 * y_val)
            if tipo == "negativo":
                rep_v = round_sig(v_ref, 3)
                assert abs(rep_v - v_ref) / max(abs(v_ref), 1e-12) <= 0.02
            else:
                rep_v = round(v_ref * 1.10, 4)
                assert abs(rep_v - v_ref) / max(abs(v_ref), 1e-12) > 0.02
            entrada = {"operation": "plug_in", "expression": expr, "substitutions": {"x": x_val, "y": y_val}, "reported_value": rep_v}
            rows.append(make_row(idx, "plug_in", tipo, f"PLG_{tipo[:3].upper()}_{k:02d}", entrada, rep_v, v_ref))

    # 4. formula (identidade simbolica; rng_formula separado preserva estado RNG das demais operacoes)
    rng_formula = np.random.default_rng(SEED)
    for tipo, count in (("negativo", N_NEG), ("positivo", N_POS)):
        for k in range(1, count + 1):
            idx += 1
            a_coef = int(rng.integers(2, 9))
            b_coef = int(rng.integers(1, 10))
            _x_unused = round(float(rng.uniform(2.0, 15.0)), 2)
            xs_eval = [round(float(v), 2) for v in rng_formula.uniform(2.0, 15.0, size=5)]
            lhs = f"{a_coef}*x + {b_coef}"
            if tipo == "negativo":
                rhs = f"{b_coef} + {a_coef}*x"
                res_ref = max(abs((a_coef * xv + b_coef) - (b_coef + a_coef * xv)) for xv in xs_eval)
                assert res_ref <= 1e-9
            else:
                b_shift = round(b_coef * 1.10, 4)
                rhs = f"{b_shift} + {a_coef}*x"
                res_ref = max(abs((a_coef * xv + b_coef) - (b_shift + a_coef * xv)) for xv in xs_eval)
                assert res_ref > 1e-9
            entrada = {"operation": "formula", "lhs": lhs, "rhs": rhs}
            rows.append(make_row(idx, "formula", tipo, f"FRM_{tipo[:3].upper()}_{k:02d}", entrada, rhs, res_ref))

    # 5. propagate_gum
    for tipo, count in (("negativo", N_NEG), ("positivo", N_POS)):
        for k in range(1, count + 1):
            idx += 1
            c1 = int(rng.integers(2, 6))
            c2 = int(rng.integers(2, 6))
            v1 = round(float(rng.uniform(5.0, 20.0)), 2)
            v2 = round(float(rng.uniform(5.0, 20.0)), 2)
            u1 = round(float(rng.uniform(0.1, 0.8)), 3)
            u2 = round(float(rng.uniform(0.1, 0.8)), 3)
            expr = f"{c1}*x + {c2}*y"
            u_c = float(np.sqrt((c1 * u1) ** 2 + (c2 * u2) ** 2))
            if tipo == "negativo":
                rep_u = round_sig(u_c, 3)
                assert abs(rep_u - u_c) / u_c <= 0.05
            else:
                rep_u = round(u_c * 1.10, 6)
                assert abs(rep_u - u_c) / u_c > 0.05
            entrada = {
                "operation": "propagate_gum",
                "expression": expr,
                "variables": {"x": {"value": v1, "u": u1}, "y": {"value": v2, "u": u2}},
                "coverage_factor_k": 1.0,
                "reported_uncertainty": rep_u,
            }
            rows.append(make_row(idx, "propagate_gum", tipo, f"GUM_{tipo[:3].upper()}_{k:02d}", entrada, rep_u, u_c))

    # 6. check_quantity_consistency
    for tipo, count in (("negativo", N_NEG), ("positivo", N_POS)):
        for k in range(1, count + 1):
            idx += 1
            base_val = round(float(rng.uniform(20.0, 200.0)), 2)
            if tipo == "negativo":
                dev = float(rng.uniform(0.0, 0.001))
                obs_val = round(base_val * (1.0 + dev), 4)
                rel_diff = abs(obs_val - base_val) / base_val
                assert rel_diff <= 0.005
            else:
                obs_val = round(base_val * 1.02, 4)
                rel_diff = abs(obs_val - base_val) / base_val
                assert rel_diff > 0.005
            entrada = {
                "quantity_id": f"Q_{k:02d}",
                "observations": [
                    {"source_type": "codigo", "location": "script.py:L10", "value": base_val},
                    {"source_type": "texto", "location": "P1", "value": obs_val},
                ],
            }
            rows.append(make_row(idx, "check_quantity_consistency", tipo, f"CQC_{tipo[:3].upper()}_{k:02d}", entrada, obs_val, rel_diff))

    # 7. sample_vs_reported
    for tipo, count in (("negativo", N_NEG), ("positivo", N_POS)):
        for k in range(1, count + 1):
            idx += 1
            n = int(rng.integers(8, 20))
            vals = np.round(rng.normal(float(rng.uniform(20.0, 80.0)), 5.0, size=n), 3).tolist()
            mean_ref = float(np.mean(vals))
            std_ref = float(np.std(vals, ddof=1))
            if tipo == "negativo":
                rep = {"mean": round_sig(mean_ref, 3), "std": round_sig(std_ref, 3)}
                assert abs(rep["mean"] - mean_ref) / abs(mean_ref) <= 0.02
                assert abs(rep["std"] - std_ref) / abs(std_ref) <= 0.02
            else:
                rep = {"mean": round(mean_ref * 1.10, 4), "std": round_sig(std_ref, 3)}
                assert abs(rep["mean"] - mean_ref) / abs(mean_ref) > 0.02
            entrada = {"operation": "sample_vs_reported", "values": vals, "reported": rep}
            rows.append(make_row(idx, "sample_vs_reported", tipo, f"SVR_{tipo[:3].upper()}_{k:02d}", entrada, rep, mean_ref))

    fieldnames = ["id", "operacao", "tipo", "caso", "entrada_json", "valor_reportado", "esperado_ref", "valor_ref", "sha256_linha"]
    with OUT_CSV.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)

    print(f"VERSIONS: scipy {scipy.__version__}, numpy {np.__version__}")
    print(f"CASOS_GERADOS: {len(rows)} | LINHAS_CSV: {len(rows) + 1}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
