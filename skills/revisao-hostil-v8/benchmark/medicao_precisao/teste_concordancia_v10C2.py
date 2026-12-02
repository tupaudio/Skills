#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
teste_concordancia_v10C2.py
Teste de concordância C6 do PROTOCOLO_v10C2.md (semente 20261203).
Compara a referência independente (REFERENCIAS_v10C.md) e as funções públicas
dos motores em scripts/engines/ para as 7 operações.
NÃO executa lote_v10C.csv. Sem eval nem exec.
"""

from __future__ import annotations

import csv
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
N_VAL = 10
LIMITE = 1e-9

OUT_CSV = BASE_DIR / "concordancia_v10C2.csv"
OUT_TXT = BASE_DIR / "concordancia_v10C2.txt"


def main() -> int:
    rng = np.random.default_rng(SEED)
    rows = []

    # 1. t_test_independent (Welch)
    max_diff = 0.0
    for _ in range(N_VAL):
        a = np.round(rng.normal(25.0, 4.0, size=int(rng.integers(8, 20))), 3).tolist()
        b = np.round(rng.normal(28.0, 4.5, size=int(rng.integers(8, 20))), 3).tolist()
        p_ref = float(stats.ttest_ind(a, b, equal_var=False).pvalue)
        res = t_test_independent(a, b, equal_var=False)
        p_mot = float(res["p_value"])
        max_diff = max(max_diff, abs(p_mot - p_ref))
    rows.append(("t_test_independent", N_VAL, max_diff, LIMITE, "passou" if max_diff <= LIMITE else "falhou", "|p_motor - p_ref|"))

    # 2. t_test_paired
    max_diff = 0.0
    for _ in range(N_VAL):
        n = int(rng.integers(8, 20))
        base = rng.normal(30.0, 5.0, size=n)
        a = np.round(base, 3).tolist()
        b = np.round(base + rng.normal(1.5, 2.0, size=n), 3).tolist()
        p_ref = float(stats.ttest_rel(a, b).pvalue)
        res = t_test_paired(a, b)
        p_mot = float(res["p_value"])
        max_diff = max(max_diff, abs(p_mot - p_ref))
    rows.append(("t_test_paired", N_VAL, max_diff, LIMITE, "passou" if max_diff <= LIMITE else "falhou", "|p_motor - p_ref|"))

    # 3. plug_in
    max_diff = 0.0
    for _ in range(N_VAL):
        c1, c2 = int(rng.integers(2, 9)), int(rng.integers(1, 9))
        x_val = round(float(rng.uniform(2.0, 15.0)), 2)
        y_val = round(float(rng.uniform(2.0, 15.0)), 2)
        v_ref = float(c1 * x_val + c2 * y_val)
        res = MathematicalFirewall.plug_in_check(f"{c1}*x + {c2}*y", {"x": x_val, "y": y_val})
        v_mot = float(res["calculated_value"])
        rel = abs(v_mot - v_ref) / max(abs(v_ref), 1e-12)
        max_diff = max(max_diff, rel)
    rows.append(("plug_in", N_VAL, max_diff, LIMITE, "passou" if max_diff <= LIMITE else "falhou", "erro relativo"))

    # 4. formula
    max_diff = 0.0
    for _ in range(N_VAL):
        a_c, b_c = int(rng.integers(2, 9)), int(rng.integers(1, 10))
        x_star = round(float(rng.uniform(2.0, 15.0)), 2)
        rhs_val = round(a_c * x_star + b_c, 6)
        res = MathematicalFirewall.check_formula(f"{a_c}*x + {b_c}", f"{rhs_val}", {"x": x_star})
        res_mot = abs(float(res["numeric_check"]["residual"]))
        max_diff = max(max_diff, res_mot)
    rows.append(("formula", N_VAL, max_diff, LIMITE, "passou" if max_diff <= LIMITE else "falhou", "residuo absoluto"))

    # 5. propagate_gum
    max_diff = 0.0
    for _ in range(N_VAL):
        c1, c2 = int(rng.integers(2, 6)), int(rng.integers(2, 6))
        v1, v2 = round(float(rng.uniform(5.0, 20.0)), 2), round(float(rng.uniform(5.0, 20.0)), 2)
        u1, u2 = round(float(rng.uniform(0.1, 0.8)), 3), round(float(rng.uniform(0.1, 0.8)), 3)
        u_ref = float(np.sqrt((c1 * u1) ** 2 + (c2 * u2) ** 2))
        res = propagate_gum(
            f"{c1}*x + {c2}*y",
            {"x": {"value": v1, "u": u1}, "y": {"value": v2, "u": u2}},
            coverage_factor_k=1.0,
        )
        u_mot = float(res["u_combined"])
        rel = abs(u_mot - u_ref) / max(abs(u_ref), 1e-12)
        max_diff = max(max_diff, rel)
    rows.append(("propagate_gum", N_VAL, max_diff, LIMITE, "passou" if max_diff <= LIMITE else "falhou", "erro relativo u_c (chave entrada 'u')"))

    # 6. check_quantity_consistency
    max_diff = 0.0
    for k in range(N_VAL):
        base_val = round(float(rng.uniform(20.0, 200.0)), 2)
        obs_val = round(base_val * 1.02, 4)
        rel_ref = abs(obs_val - base_val) / base_val
        res = check_quantity_consistency(
            f"QC_{k}",
            [
                {"source_type": "codigo", "location": "s.py:1", "value": base_val},
                {"source_type": "texto", "location": "P1", "value": obs_val},
            ],
        )
        divs = res.get("divergences") or []
        if divs:
            d0 = divs[0]
            rel_mot = abs(float(d0["divergent_value"]) - float(d0["anchor_value"])) / abs(float(d0["anchor_value"]))
        else:
            rel_mot = float("nan")
        max_diff = max(max_diff, abs(rel_mot - rel_ref))
    rows.append(("check_quantity_consistency", N_VAL, max_diff, LIMITE, "passou" if max_diff <= LIMITE else "falhou", "|rel_diff_motor - rel_diff_ref|"))

    # 7. sample_vs_reported
    max_diff = 0.0
    for _ in range(N_VAL):
        vals = np.round(rng.normal(50.0, 5.0, size=int(rng.integers(8, 20))), 3).tolist()
        mean_ref = float(np.mean(vals))
        std_ref = float(np.std(vals, ddof=1))
        res = sample_vs_reported(vals, {"mean": round(mean_ref, 3), "std": round(std_ref, 3)})
        comp = res["calculated"]
        d_mean = abs(float(comp["mean"]) - mean_ref)
        d_std = abs(float(comp["std"]) - std_ref)
        max_diff = max(max_diff, d_mean, d_std)
    rows.append(("sample_vs_reported", N_VAL, max_diff, LIMITE, "passou" if max_diff <= LIMITE else "falhou", "max(|mean|, |std|)"))

    with OUT_CSV.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["operacao", "n_valores", "diferenca_maxima", "limite", "resultado", "observacao"])
        for r in rows:
            w.writerow([r[0], r[1], f"{r[2]:.3e}", f"{r[3]:.1e}", r[4], r[5]])

    todas_ok = all(r[4] == "passou" for r in rows)
    conclusao = "passou em todas" if todas_ok else "falhou em alguma"
    OUT_TXT.write_text(
        f"Teste de concordancia C6 (semente {SEED}, scipy {scipy.__version__}, numpy {np.__version__})\n"
        f"Conclusao geral: {conclusao}\n",
        encoding="utf-8",
    )

    for r in rows:
        print(f"{r[0]:28} | n={r[1]} | diff_max={r[2]:.3e} | {r[4]}")
    print(f"CONCLUSAO: {conclusao}")
    return 0 if todas_ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
