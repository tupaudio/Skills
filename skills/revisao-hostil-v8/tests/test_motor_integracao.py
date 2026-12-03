"""Testes unitários, de contrato e negativos para motor_integracao.py (Fase 8)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.common import SCHEMA_VERSION
from scripts.common.evidence import create_evidence, create_finding, utc_now_iso
from scripts.common.schema_validator import validate_contract
from scripts.engines.motor_integracao import (
    MAX_MOTOR_OUTPUTS,
    integrate_motors,
    run_motor,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = REPO_ROOT / "scripts" / "engines" / "motor_integracao.py"


def _make_motor_output(
    motor_id: str,
    *,
    run_id: str | None = "RUN-2026-001",
    status: str = "OK",
    achados: list[dict] | None = None,
) -> dict:
    ach = achados or []
    return {
        "schema_version": SCHEMA_VERSION,
        "motor_id": motor_id,
        "motor_version": "0.1.0",
        "run_id": run_id,
        "deterministico": True,
        "status": "COM_ACHADOS" if ach else status,
        "timestamp": utc_now_iso(),
        "artefato_alvo": "artigo.tex",
        "hash_artefato": None,
        "metricas": {"itens": len(ach)},
        "resultados": {"ok": True},
        "achados": ach,
        "limitacoes": [],
    }


def test_integrate_clean_motors_ok_and_valid_schema() -> None:
    m1 = _make_motor_output("motor_dimensional")
    m2 = _make_motor_output("motor_estatistico")
    out = run_motor({"motor_outputs": [m1, m2]}, run_id="RUN-2026-001")

    assert out["status"] == "OK"
    assert out["achados"] == []
    assert out["metricas"]["motores_inspecionados"] == 2
    assert out["metricas"]["violacoes_schema"] == 0
    assert out["metricas"]["conflitos"] == 0
    assert validate_contract(out, "schema_motor.json", raise_on_error=False) == []


def test_detects_schema_violation_in_motor_output() -> None:
    bad = {"motor_id": "motor_quebrado", "status": "STATUS_INEXISTENTE"}
    out = run_motor({"motor_outputs": [bad]}, run_id="RUN-2026-001")

    assert out["status"] == "COM_ACHADOS"
    assert out["metricas"]["violacoes_schema"] == 1
    assert any(a["categoria"] == "integracao_schema_motor" for a in out["achados"])
    assert validate_contract(out, "schema_motor.json", raise_on_error=False) == []


def test_detects_duplicate_finding_id_and_state_conflict() -> None:
    ev1 = create_evidence("EV-1", "numerica", "artigo.tex", "Sec 2", "x=1", motor_origem="motor_a")
    ev2 = create_evidence("EV-2", "numerica", "artigo.tex", "Sec 2", "x=1", motor_origem="motor_b")
    f1 = create_finding("ACH-DUP-001", "Erro X", "calculo", "CRITICO", "ALTA", "Sec 2", "desc", [ev1], estado="CONFIRMADO")
    f2 = create_finding("ACH-DUP-001", "Erro X", "calculo", "MENOR", "BAIXA", "Sec 2", "desc", [ev2], estado="REJEITADO")

    out = run_motor(
        {"motor_outputs": [_make_motor_output("motor_a", achados=[f1]), _make_motor_output("motor_b", achados=[f2])]},
        run_id="RUN-2026-001",
    )

    assert out["status"] == "COM_ACHADOS"
    assert any(d["type"] == "duplicate_finding_id" for d in out["resultados"]["duplicidades"])
    assert any(c["type"] == "finding_id_state_or_severity_conflict" for c in out["resultados"]["conflitos"])
    assert any(c["type"] == "motor_status_conflict_same_target" for c in out["resultados"]["conflitos"])
    assert validate_contract(out, "schema_motor.json", raise_on_error=False) == []


def test_detects_incompatible_evidences_between_motors() -> None:
    ev1 = create_evidence(
        "EV-M1",
        "numerica",
        "artigo.tex",
        "Tabela 1, L3",
        "valor=10.0",
        objeto_id="Q1",
        valor_calculado=10.0,
        motor_origem="motor_matematico",
    )
    ev2 = create_evidence(
        "EV-M2",
        "numerica",
        "artigo.tex",
        "Tabela 1, L3",
        "valor=12.5",
        objeto_id="Q1",
        valor_calculado=12.5,
        motor_origem="motor_estatistico",
    )
    f1 = create_finding("ACH-1", "Divergencia 1", "calculo", "MAIOR", "ALTA", "Tabela 1, L3", "d1", [ev1], estado="CONFIRMADO")
    f2 = create_finding("ACH-2", "Divergencia 2", "estatistica", "MAIOR", "ALTA", "Tabela 1, L3", "d2", [ev2], estado="CONFIRMADO")

    out = run_motor(
        {
            "motor_outputs": [
                _make_motor_output("motor_matematico", achados=[f1]),
                _make_motor_output("motor_estatistico", achados=[f2]),
            ]
        }
    )

    assert out["metricas"]["evidencias_incompativeis"] == 1
    assert any(a["categoria"] == "integracao_evidencia_incompativel" for a in out["achados"])


def test_detects_run_id_divergence_between_motors_and_manifest() -> None:
    m1 = _make_motor_output("motor_a", run_id="RUN-001")
    m2 = _make_motor_output("motor_b", run_id="RUN-002")
    out = run_motor({"motor_outputs": [m1, m2], "run_manifest": {"run_id": "RUN-001"}})

    types = {c["type"] for c in out["resultados"]["conflitos"]}
    assert "run_id_divergence_between_motors" in types
    assert "run_id_mismatch_manifest" in types


def test_invalid_payload_returns_erro_validacao() -> None:
    out = run_motor({"motor_outputs": "nao_e_lista"})
    assert out["status"] == "ERRO_VALIDACAO"
    assert validate_contract(out, "schema_motor.json", raise_on_error=False) == []

    with pytest.raises(ValueError, match="excede o limite"):
        integrate_motors([{} for _ in range(MAX_MOTOR_OUTPUTS + 1)])


def test_cli_roundtrip(tmp_path: Path) -> None:
    inp = tmp_path / "in.json"
    out_p = tmp_path / "out.json"
    inp.write_text(json.dumps({"motor_outputs": [_make_motor_output("motor_dimensional")]}), encoding="utf-8")

    proc = subprocess.run(
        [sys.executable, str(SCRIPT_PATH), "--input", str(inp), "--out", str(out_p), "--run-id", "RUN-CLI"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    data = json.loads(out_p.read_text(encoding="utf-8"))
    assert data["status"] == "OK"
    assert data["run_id"] == "RUN-CLI"
    assert validate_contract(data, "schema_motor.json", raise_on_error=False) == []
