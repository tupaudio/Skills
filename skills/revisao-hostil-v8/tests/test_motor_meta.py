"""Testes unitários, de contrato e negativos para motor_meta.py (Fase 8)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from scripts.common.schema_validator import validate_contract
from scripts.engines.motor_meta import run_motor

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = REPO_ROOT / "scripts" / "engines" / "motor_meta.py"


def test_meta_clean_campaign_approves_stop() -> None:
    payload = {
        "run_manifest": {
            "expected_motors": ["motor_dimensional", "motor_estatistico"],
            "expected_gates": ["G01", "G02"],
            "verified_gates": ["G01", "G02"],
        },
        "motor_outputs": [
            {"motor_id": "motor_dimensional", "status": "OK", "achados": []},
            {"motor_id": "motor_estatistico", "status": "OK", "achados": []},
        ],
        "historico_iteracoes": [
            {"iteracao": 1, "achados": []},
        ],
    }
    out = run_motor(payload, run_id="RUN-META-1")
    assert out["status"] == "OK"
    assert out["achados"] == []
    assert out["resultados"]["criterio_parada"]["decisao"] == "PARAR_APROVADO"
    assert validate_contract(out, "schema_motor.json", raise_on_error=False) == []


def test_meta_detects_missing_motor_and_failed_motor() -> None:
    payload = {
        "expected_motors": ["motor_dimensional", "motor_estatistico", "motor_dados"],
        "motor_outputs": [
            {"motor_id": "motor_dimensional", "status": "OK", "achados": []},
            {"motor_id": "motor_estatistico", "status": "ERRO_EXECUCAO", "achados": []},
        ],
    }
    out = run_motor(payload)
    assert out["status"] == "COM_ACHADOS"
    assert out["resultados"]["cobertura"]["motores_ausentes"] == ["motor_dados"]
    assert len(out["resultados"]["cobertura"]["motores_com_erro"]) == 1
    assert out["resultados"]["criterio_parada"]["decisao"] == "BLOQUEADO_PROCESSO"
    assert validate_contract(out, "schema_motor.json", raise_on_error=False) == []


def test_meta_detects_silent_disappearance_and_improper_closure() -> None:
    payload = {
        "historico_iteracoes": [
            {
                "iteracao": 1,
                "achados": [
                    {"id": "ACH-001", "estado": "CONFIRMADO"},
                    {"id": "ACH-002", "estado": "PATCH_APLICADO"},
                ],
            },
            {
                "iteracao": 2,
                "achados": [
                    {
                        "id": "ACH-002",
                        "estado": "FECHADO",
                        "historico_estados": [{"de": "PATCH_APLICADO", "para": "FECHADO", "reauditado": False}],
                    }
                ],
            },
        ]
    }
    out = run_motor(payload)
    cats = {a["categoria"] for a in out["achados"]}
    assert "meta_desaparecimento_achado" in cats
    assert "meta_fechamento_sem_reauditoria" in cats
    assert out["resultados"]["criterio_parada"]["decisao"] == "BLOQUEADO_PROCESSO"
    assert validate_contract(out, "schema_motor.json", raise_on_error=False) == []


def test_meta_detects_redundancy_and_iteration_limit() -> None:
    blocking = [{"id": "ACH-1", "gravidade": "CRITICO", "estado": "CONFIRMADO"}]
    payload = {
        "motor_outputs": [{"motor_id": "motor_dados", "status": "COM_ACHADOS", "achados": blocking}],
        "historico_iteracoes": [
            {"iteracao": 1, "achados": blocking},
            {"iteracao": 2, "achados": blocking},
        ],
        "max_iterations": 4,
    }
    out = run_motor(payload)
    assert out["resultados"]["criterio_parada"]["decisao"] == "PARAR_ESTAGNADO"
    assert any(a["categoria"] == "meta_iteracao_redundante" for a in out["achados"])

    payload_limit = {
        "motor_outputs": [{"motor_id": "motor_dados", "status": "COM_ACHADOS", "achados": blocking}],
        "historico_iteracoes": [
            {"iteracao": 1, "achados": [{"id": "ACH-1", "estado": "ABERTO"}]},
            {"iteracao": 2, "achados": [{"id": "ACH-1", "estado": "CONFIRMADO"}]},
        ],
        "max_iterations": 2,
    }
    out_lim = run_motor(payload_limit)
    assert out_lim["resultados"]["criterio_parada"]["decisao"] == "PARAR_LIMITE_ITERACOES"


def test_meta_invalid_payload_and_cli_roundtrip(tmp_path: Path) -> None:
    err_out = run_motor({"max_iterations": 0})
    assert err_out["status"] == "ERRO_VALIDACAO"
    assert validate_contract(err_out, "schema_motor.json", raise_on_error=False) == []

    inp = tmp_path / "meta_in.json"
    out_p = tmp_path / "meta_out.json"
    inp.write_text(json.dumps({"motor_outputs": [], "historico_iteracoes": []}), encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, str(SCRIPT_PATH), "--input", str(inp), "--out", str(out_p), "--run-id", "RUN-M"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    data = json.loads(out_p.read_text(encoding="utf-8"))
    assert data["status"] == "OK"
    assert validate_contract(data, "schema_motor.json", raise_on_error=False) == []
