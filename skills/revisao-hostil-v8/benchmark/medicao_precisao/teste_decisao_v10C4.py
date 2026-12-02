#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
teste_decisao_v10C4.py
Teste de concordância de decisão C6 (semente 20261203) para as 7 operações:
5 negativos + 5 positivos por operação = 70 casos de controle.
Compara decisão (discrepancia | sem_discrepancia) e grandeza numérica (<= 1e-9).
Sem eval nem exec. Sem alterar tolerâncias.
"""

from __future__ import annotations

import csv
import math
import sys
from pathlib import Path

import numpy as np
import scipy
from scipy import stats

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

SEED = 20261203
N_NEG = 5
N_POS = 5
LIMITE = 1e-9

OUT_CSV = BASE_DIR / "concordancia_decisao_v10C4.csv"
OUT_TXT = BASE_DIR / "concordancia_decisao_v10C4.txt"


def round_sig(x: float, sig: int = 3) -> float:
    if x == 0.0:
        return 0.0
    return round(x, sig - 1 - int(math.floor(math.log10(abs(x)))))


def main() -> int:
    rng = np.random.default_rng(SEED)
    results = []

    # 1. t_test_independent
    conc, errs, max_diff = 0, 0, 0.0
    for tipo, cnt in (("negativo", N_NEG), ("positivo", N_POS)):
        esp = "sem_discrepancia" if tipo == "negativo" else "discrepancia"
        for _ in range(cnt):
            a = np.round(rng.normal(25.0, 4.0, size=int(rng.integers(8, 20))), 3).tolist()
            b = np.round(rng.normal(28.0, 4.5, size=int(rng.integers(8, 20))), 3).tolist()
            p_ref = float(stats.ttest_ind(a, b, equal_var=False).pvalue)
            rep_p = round(p_ref, 3) if tipo == "negativo" else (min(1.0, round(p_ref + 0.05, 4)) if p_ref <= 0.90 else max(0.0, round(p_ref - 0.05, 4)))
            try:
                res = t_test_independent(a, b, equal_var=False, reported_p=rep_p)
                dec = "discrepancia" if res.get("status") == "discrepancy_detected" else "sem_discrepancia"
                conc += int(dec == esp)
                max_diff = max(max_diff, abs(float(res["p_value"]) - p_ref))
            except Exception:
                errs += 1
    ok = (conc == 10 and errs == 0 and max_diff <= LIMITE)
    results.append(("t_test_independent", 10, conc, errs, f"{max_diff:.3e}", "passou" if ok else "falhou"))

    # 2. t_test_paired
    conc, errs, max_diff = 0, 0, 0.0
    for tipo, cnt in (("negativo", N_NEG), ("positivo", N_POS)):
        esp = "sem_discrepancia" if tipo == "negativo" else "discrepancia"
        for _ in range(cnt):
            n = int(rng.integers(8, 20))
            base = rng.normal(30.0, 5.0, size=n)
            a = np.round(base, 3).tolist()
            b = np.round(base + rng.normal(1.5, 2.0, size=n), 3).tolist()
            p_ref = float(stats.ttest_rel(a, b).pvalue)
            rep_p = round(p_ref, 3) if tipo == "negativo" else (min(1.0, round(p_ref + 0.05, 4)) if p_ref <= 0.90 else max(0.0, round(p_ref - 0.05, 4)))
            try:
                res = t_test_paired(a, b, reported_p=rep_p)
                dec = "discrepancia" if res.get("status") == "discrepancy_detected" else "sem_discrepancia"
                conc += int(dec == esp)
                max_diff = max(max_diff, abs(float(res["p_value"]) - p_ref))
            except Exception:
                errs += 1
    ok = (conc == 10 and errs == 0 and max_diff <= LIMITE)
    results.append(("t_test_paired", 10, conc, errs, f"{max_diff:.3e}", "passou" if ok else "falhou"))

    # 3. plug_in
    conc, errs, max_diff = 0, 0, 0.0
    for tipo, cnt in (("negativo", N_NEG), ("positivo", N_POS)):
        esp = "sem_discrepancia" if tipo == "negativo" else "discrepancia"
        for _ in range(cnt):
            c1, c2 = int(rng.integers(2, 9)), int(rng.integers(1, 9))
            x_v, y_v = round(float(rng.uniform(2.0, 15.0)), 2), round(float(rng.uniform(2.0, 15.0)), 2)
            v_ref = float(c1 * x_v + c2 * y_v)
            rep_v = round_sig(v_ref, 3) if tipo == "negativo" else round(v_ref * 1.10, 4)
            try:
                res = MathematicalFirewall.plug_in_check(f"{c1}*x + {c2}*y", {"x": x_v, "y": y_v}, reported_value=rep_v)
                dec = "discrepancia" if res.get("status") == "discrepancy_detected" else "sem_discrepancia"
                conc += int(dec == esp)
                max_diff = max(max_diff, abs(float(res["calculated_value"]) - v_ref) / max(abs(v_ref), 1e-12))
            except Exception:
                errs += 1
    ok = (conc == 10 and errs == 0 and max_diff <= LIMITE)
    results.append(("plug_in", 10, conc, errs, f"{max_diff:.3e}", "passou" if ok else "falhou"))

    # 4. formula (nova definição de identidade)
    conc, errs = 0, 0
    for tipo, cnt in (("negativo", N_NEG), ("positivo", N_POS)):
        esp = "sem_discrepancia" if tipo == "negativo" else "discrepancia"
        for _ in range(cnt):
            a_c, b_c = int(rng.integers(2, 9)), int(rng.integers(1, 10))
            lhs = f"{a_c}*x + {b_c}"
            rhs = f"{b_c} + {a_c}*x" if tipo == "negativo" else f"{round(b_c * 1.10, 4)} + {a_c}*x"
            try:
                res = MathematicalFirewall.check_formula(lhs, rhs)
                dec = "discrepancia" if res.get("status") == "discrepancy_detected" else "sem_discrepancia"
                conc += int(dec == esp)
            except Exception:
                errs += 1
    ok = (conc == 10 and errs == 0)
    results.append(("formula", 10, conc, errs, "nao_aplicavel_simbolico", "passou" if ok else "falhou"))

    # 5. propagate_gum
    conc, errs, max_diff = 0, 0, 0.0
    for tipo, cnt in (("negativo", N_NEG), ("positivo", N_POS)):
        esp = "sem_discrepancia" if tipo == "negativo" else "discrepancia"
        for _ in range(cnt):
            c1, c2 = int(rng.integers(2, 6)), int(rng.integers(2, 6))
            v1, v2 = round(float(rng.uniform(5.0, 20.0)), 2), round(float(rng.uniform(5.0, 20.0)), 2)
            u1, u2 = round(float(rng.uniform(0.1, 0.8)), 3), round(float(rng.uniform(0.1, 0.8)), 3)
            u_ref = float(np.sqrt((c1 * u1) ** 2 + (c2 * u2) ** 2))
            rep_u = round_sig(u_ref, 3) if tipo == "negativo" else round(u_ref * 1.10, 6)
            try:
                res = propagate_gum(
                    f"{c1}*x + {c2}*y",
                    {"x": {"value": v1, "u": u1}, "y": {"value": v2, "u": u2}},
                    coverage_factor_k=1.0,
                    reported_uncertainty=rep_u,
                )
                dec = "discrepancia" if res.get("status") == "discrepancy_detected" else "sem_discrepancia"
                conc += int(dec == esp)
                max_diff = max(max_diff, abs(float(res["u_combined"]) - u_ref) / max(abs(u_ref), 1e-12))
            except Exception:
                errs += 1
    ok = (conc == 10 and errs == 0 and max_diff <= LIMITE)
    results.append(("propagate_gum", 10, conc, errs, f"{max_diff:.3e}", "passou" if ok else "falhou"))

    # 6. check_quantity_consistency
    conc, errs, max_diff = 0, 0, 0.0
    for tipo, cnt in (("negativo", N_NEG), ("positivo", N_POS)):
        esp = "sem_discrepancia" if tipo == "negativo" else "discrepancia"
        for k in range(cnt):
            base_val = round(float(rng.uniform(20.0, 200.0)), 2)
            obs_val = round(base_val * (1.0 + float(rng.uniform(0.0, 0.001))), 4) if tipo == "negativo" else round(base_val * 1.02, 4)
            rel_ref = abs(obs_val - base_val) / base_val
            try:
                res = check_quantity_consistency(
                    f"Q_{tipo}_{k}",
                    [
                        {"source_type": "codigo", "location": "s.py:1", "value": base_val},
                        {"source_type": "texto", "location": "P1", "value": obs_val},
                    ],
                )
                divs = res.get("divergences") or []
                dec = "discrepancia" if (res.get("status") == "discrepancy_detected" or len(divs) > 0) else "sem_discrepancia"
                conc += int(dec == esp)
                if divs:
                    d0 = divs[0]
                    rel_mot = abs(float(d0["divergent_value"]) - float(d0["anchor_value"])) / abs(float(d0["anchor_value"]))
                    max_diff = max(max_diff, abs(rel_mot - rel_ref))
            except Exception:
                errs += 1
    ok = (conc == 10 and errs == 0 and max_diff <= LIMITE)
    results.append(("check_quantity_consistency", 10, conc, errs, f"{max_diff:.3e}", "passou" if ok else "falhou"))

    # 7. sample_vs_reported
    conc, errs, max_diff = 0, 0, 0.0
    for tipo, cnt in (("negativo", N_NEG), ("positivo", N_POS)):
        esp = "sem_discrepancia" if tipo == "negativo" else "discrepancia"
        for _ in range(cnt):
            vals = np.round(rng.normal(50.0, 5.0, size=int(rng.integers(8, 20))), 3).tolist()
            mean_ref = float(np.mean(vals))
            std_ref = float(np.std(vals, ddof=1))
            rep = {"mean": round_sig(mean_ref, 3), "std": round_sig(std_ref, 3)} if tipo == "negativo" else {"mean": round(mean_ref * 1.10, 4), "std": round_sig(std_ref, 3)}
            try:
                res = sample_vs_reported(vals, rep)
                dec = "discrepancia" if res.get("status") == "discrepancy_detected" else "sem_discrepancia"
                conc += int(dec == esp)
                calc = res["calculated"]
                max_diff = max(max_diff, abs(float(calc["mean"]) - mean_ref), abs(float(calc["std"]) - std_ref))
            except Exception:
                errs += 1
    ok = (conc == 10 and errs == 0 and max_diff <= LIMITE)
    results.append(("sample_vs_reported", 10, conc, errs, f"{max_diff:.3e}", "passou" if ok else "falhou"))

    with OUT_CSV.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["operacao", "n_casos", "concordam_decisao", "erros", "diferenca_maxima_numerica", "resultado"])
        w.writerows(results)

    failed = [r[0] for r in results if r[5] != "passou"]
    conclusao = "passou em todas (7/7)" if not failed else f"falhou em {len(failed)} operacoes: {', '.join(failed)}"
    OUT_TXT.write_text(
        f"C6 de decisao v0.10-C4 (semente {SEED}, scipy {scipy.__version__}, numpy {np.__version__})\n"
        f"Conclusao: {conclusao}\n",
        encoding="utf-8",
    )

    for r in results:
        print(f"{r[0]:28} | n={r[1]} | conc={r[2]}/10 | err={r[3]} | diff={r[4]} | {r[5]}")
    print(f"CONCLUSAO: {conclusao}")
    return 0 if not failed else 2


if __name__ == "__main__":
    raise SystemExit(main())
