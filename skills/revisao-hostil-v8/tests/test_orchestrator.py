"""Testes de integração fim a fim para orchestrator.py (Fase 8)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from scripts.common.schema_validator import validate_contract
from scripts.orchestrator import run_campaign

REPO_ROOT = Path(__file__).resolve().parents[1]
ORCH_SCRIPT = REPO_ROOT / "scripts" / "orchestrator.py"


def test_orchestrator_runs_real_engine_integracao_and_meta(tmp_path: Path) -> None:
    sample = tmp_path / "artigo.txt"
    sample.write_text("conteudo de teste", encoding="utf-8")
    out_dir = tmp_path / "run_out"

    summary = run_campaign(
        run_id="RUN-ORCH-001",
        out_dir=out_dir,
        artefato_alvo=sample,
        engine_jobs=[
            {
                "motor_id": "motor_metadados",
                "payload": {"files": [str(sample)]},
            }
        ],
    )

    assert summary["motor_outputs_count"] == 1
    assert summary["integracao"]["status"] == "OK"
    assert summary["meta"]["status"] == "OK"
    assert summary["criterio_parada"]["decisao"] == "PARAR_APROVADO"
    assert validate_contract(summary["integracao"], "schema_motor.json", raise_on_error=False) == []
    assert validate_contract(summary["meta"], "schema_motor.json", raise_on_error=False) == []

    for fname in ("run_manifest.json", "output_motor_integracao.json", "output_motor_meta.json", "campaign_summary.json"):
        assert (out_dir / fname).is_file()


def test_orchestrator_blocks_process_when_engine_missing(tmp_path: Path) -> None:
    out_dir = tmp_path / "run_missing"
    summary = run_campaign(
        run_id="RUN-ORCH-002",
        out_dir=out_dir,
        engine_jobs=[{"motor_id": "motor_inexistente_xyz", "payload": {}}],
    )

    assert summary["criterio_parada"]["decisao"] == "BLOQUEADO_PROCESSO"
    assert summary["meta"]["status"] == "COM_ACHADOS"


def test_orchestrator_cli_roundtrip(tmp_path: Path) -> None:
    sample = tmp_path / "doc.md"
    sample.write_text("# Titulo\n", encoding="utf-8")
    cfg = tmp_path / "campaign.json"
    out_dir = tmp_path / "cli_out"
    cfg.write_text(
        json.dumps(
            {
                "run_id": "RUN-CLI-001",
                "artefato_alvo": str(sample),
                "engine_jobs": [{"motor_id": "motor_metadados", "payload": {"files": [str(sample)]}}],
            }
        ),
        encoding="utf-8",
    )

    proc = subprocess.run(
        [sys.executable, str(ORCH_SCRIPT), "--config", str(cfg), "--out-dir", str(out_dir)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    decision = json.loads(proc.stdout)
    assert decision["decisao"] == "PARAR_APROVADO"
    assert (out_dir / "campaign_summary.json").is_file()
