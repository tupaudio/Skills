"""Suíte de regressão de validação prática com casos 100% fictícios.

Finalidade: regressão controlada do uso prático dos motores determinísticos.
NÃO mede precisão nem recall em manuscritos reais.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import pytest

from scripts.common.schema_validator import validate_contract
from scripts.engines import (
    motor_consistencia_cruzada,
    motor_dados,
    motor_dimensional,
    motor_estatistico,
    motor_incerteza,
    motor_matematico,
)

MOTOR_REGISTRY = {
    "motor_consistencia_cruzada": motor_consistencia_cruzada,
    "motor_dados": motor_dados,
    "motor_dimensional": motor_dimensional,
    "motor_estatistico": motor_estatistico,
    "motor_incerteza": motor_incerteza,
    "motor_matematico": motor_matematico,
}

FIXTURES_PATH = Path(__file__).with_name("fixtures_validacao.json")
_RAW_FIXTURES = json.loads(FIXTURES_PATH.read_text(encoding="utf-8"))
_CASES: list[dict[str, Any]] = _RAW_FIXTURES["cases"]

NUM_REL_TOL = 1e-6
NUM_ABS_TOL = 1e-9


def _extract_item(envelope: dict[str, Any]) -> dict[str, Any]:
    res = envelope["resultados"]
    if "results" in res:
        return res["results"][0]
    if "quantities" in res:
        return res["quantities"][0]
    return res


def _strip_keys(obj: Any, excluded: set[str]) -> Any:
    if isinstance(obj, dict):
        return {k: _strip_keys(v, excluded) for k, v in obj.items() if k not in excluded}
    if isinstance(obj, list):
        return [_strip_keys(item, excluded) for item in obj]
    return obj


# F07 é snapshot do comportamento atual (limitação conhecida, não desejada).
# O comportamento desejado está em test_limitacao_conhecida_f07_reported_p_cruza_alpha.
@pytest.mark.parametrize("caso", _CASES, ids=[c["id"] for c in _CASES])
def test_validacao_pratica_caso(caso: dict[str, Any]) -> None:
    cid = caso["id"]
    motor = MOTOR_REGISTRY[caso["motor"]]
    exp = caso["esperado"]

    out = motor.run_motor(caso["payload"])
    validate_contract(out, "schema_motor.json")

    assert out["status"] == exp["envelope_status"]
    item = _extract_item(out)
    assert item["status"] == exp["item_status"]
    assert len(out["achados"]) == exp["n_achados"]
    assert [a["estado"] for a in out["achados"]] == exp["estados_achados"]

    if "calculated_value" in exp:
        assert math.isclose(item["calculated_value"], exp["calculated_value"], rel_tol=NUM_REL_TOL, abs_tol=NUM_ABS_TOL)
    if "converted_value" in exp:
        assert math.isclose(item["converted_value"], exp["converted_value"], rel_tol=NUM_REL_TOL, abs_tol=NUM_ABS_TOL)
    if "consistent" in exp:
        assert item["consistent"] is exp["consistent"]
    if "homogeneous" in exp:
        assert item["homogeneous"] is exp["homogeneous"]
    if "symbolic_equivalence" in exp:
        assert item["symbolic_equivalence"] == exp["symbolic_equivalence"]
        assert item["symbolically_equal"] is exp["symbolically_equal"]
    if "p_value" in exp:
        assert math.isclose(item["p_value"], exp["p_value"], rel_tol=NUM_REL_TOL, abs_tol=NUM_ABS_TOL)
    if "significant_at_alpha" in exp:
        assert item["significant_at_alpha"] is exp["significant_at_alpha"]
    if "lower" in exp:
        assert math.isclose(item["lower"], exp["lower"], rel_tol=NUM_REL_TOL, abs_tol=NUM_ABS_TOL)
    if "upper" in exp:
        assert math.isclose(item["upper"], exp["upper"], rel_tol=NUM_REL_TOL, abs_tol=NUM_ABS_TOL)
    if "power" in exp:
        assert math.isclose(item["power"], exp["power"], rel_tol=NUM_REL_TOL, abs_tol=NUM_ABS_TOL)
        assert item["adequate_80pct"] is exp["adequate_80pct"]
    if "u_combined" in exp:
        assert math.isclose(item["u_combined"], exp["u_combined"], rel_tol=NUM_REL_TOL, abs_tol=NUM_ABS_TOL)
    if "matches_within_tolerance" in exp:
        assert item["matches_within_tolerance"] is exp["matches_within_tolerance"]
        assert math.isclose(item["rel_tolerance_pct"], exp["rel_tolerance_pct"], rel_tol=NUM_REL_TOL, abs_tol=NUM_ABS_TOL)
        assert 0.0 < item["relative_error_pct"] < exp["rel_tolerance_pct"]
    if "total_p_values" in exp:
        assert item["total_p_values"] == exp["total_p_values"]
        assert item["ratio_near_threshold"] is None
        assert item["investigation_recommended"] is exp["investigation_recommended"]

    if cid == "V10":
        assert item["anchor"]["source_type"] == exp["anchor_source"]
        assert item["anchor"]["location"] == exp["anchor_location"]
        ach = out["achados"][0]
        assert ach["localizacao"] == exp["achado_localizacao"]
        assert "Secao 4" in ach["acao_recomendada"]
        assert "Tabela 3" in ach["acao_recomendada"]
        for campo in ("localizacao", "descricao", "impacto", "acao_recomendada"):
            assert "None" not in ach[campo]
        assert "None" not in ach["evidencias"][0]["localizacao"]

    if cid == "V11":
        assert item["success"] is False
        assert "location" in item["error"]

    if cid == "V12":
        node_ids = [n["node_id"] for n in item["graph"]["nodes"]]
        assert node_ids == exp["node_ids"]
        edges = item["graph"]["edges"]
        assert len(edges) == 1
        assert edges[0]["from"] != edges[0]["to"]
        ach = out["achados"][0]
        assert "(codigo)" in ach["acao_recomendada"]
        assert "(texto)" in ach["acao_recomendada"]
        assert ach["evidencias"][0]["localizacao"] == "sim.py (codigo) <-> sim.py (texto)"

    if cid == "F04":
        assert item["p_value"] is None

    if exp.get("check_order_invariance") == "full_envelope":
        q0 = caso["payload"]["quantities"][0]
        rev_payload = {
            "quantities": [
                {
                    "quantity_id": q0["quantity_id"],
                    "observations": list(reversed(q0["observations"])),
                }
            ]
        }
        out_rev = motor.run_motor(rev_payload)
        validate_contract(out_rev, "schema_motor.json")
        assert _strip_keys(out, {"timestamp"}) == _strip_keys(out_rev, {"timestamp"})

    if exp.get("check_order_invariance") == "known_limitation_node_suffix_order_dependent":
        q0 = caso["payload"]["quantities"][0]
        rev_payload = {
            "quantities": [
                {
                    "quantity_id": q0["quantity_id"],
                    "observations": list(reversed(q0["observations"])),
                }
            ]
        }
        out_rev = motor.run_motor(rev_payload)
        validate_contract(out_rev, "schema_motor.json")
        # Achados são idênticos ignorando id, evidencia_id e timestamp
        assert _strip_keys(out["achados"], {"id", "evidencia_id", "timestamp"}) == _strip_keys(
            out_rev["achados"], {"id", "evidencia_id", "timestamp"}
        )
        # LIMITAÇÃO CONHECIDA (não é comportamento desejado; documentada no CHANGELOG):
        # no ramo assimétrico com colisão entre observações não-âncora, o mapeamento #1/#2
        # em graph.nodes acompanha a ordem de entrada.
        nodes_ord1 = {n["node_id"]: n["raw_value"] for n in item["graph"]["nodes"]}
        nodes_ord2 = {n["node_id"]: n["raw_value"] for n in _extract_item(out_rev)["graph"]["nodes"]}
        assert nodes_ord1 == {
            "grandeza_f05:sim.py": 10.0,
            "grandeza_f05:p.1#1": 10.0,
            "grandeza_f05:p.1#2": 12.0,
        }
        assert nodes_ord2 == {
            "grandeza_f05:sim.py": 10.0,
            "grandeza_f05:p.1#1": 12.0,
            "grandeza_f05:p.1#2": 10.0,
        }


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason=(
        "LIMITACAO CONHECIDA (8.1.0): tolerancia absoluta fixa de 0.01 em reported_p "
        "nao sinaliza divergencia que cruza alpha=0.05 (caso F07). Corrigir na 8.1.1; "
        "ao corrigir, este teste passa (XPASS) e o marcador deve ser removido."
    ),
)
def test_limitacao_conhecida_f07_reported_p_cruza_alpha() -> None:
    caso = next(c for c in _CASES if c["id"] == "F07")
    out = MOTOR_REGISTRY[caso["motor"]].run_motor(caso["payload"])
    validate_contract(out, "schema_motor.json")
    # Comportamento desejado: divergência de significância deve gerar achado.
    assert len(out["achados"]) >= 1
