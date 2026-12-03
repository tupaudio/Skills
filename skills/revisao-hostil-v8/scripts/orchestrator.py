#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Orquestrador determinístico da Revisão Hostil v8 (Fase 8).

Conecta o pipeline determinístico fim a fim:
1. Carrega perfil YAML opcional (via profile_loader.py) e monta o run_manifest.
2. Executa payloads de motores determinísticos configurados (via subprocesso isolado
   ou diretamente via lista de saídas já produzidas).
3. Executa motor_integracao.py sobre todas as saídas dos motores + run_manifest.
4. Executa motor_meta.py sobre run_manifest + saídas + histórico de iterações.
5. Persiste o pacote determinístico completo no diretório de saída (--out-dir).
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from scripts.common import SCHEMA_VERSION
from scripts.common.evidence import utc_now_iso
from scripts.common.profile_loader import load_profile
from scripts.common.provenance import sha256_file
from scripts.common.validation import MAX_JSON_PAYLOAD_BYTES, read_bounded_json, sanitize_for_json
from scripts.engines.motor_integracao import run_motor as run_integracao
from scripts.engines.motor_meta import run_motor as run_meta

ORCHESTRATOR_VERSION = "0.1.0"
ENGINES_DIR = _REPO_ROOT / "scripts" / "engines"
DEFAULT_ENGINE_TIMEOUT_S = 60


def _run_engine_subprocess(
    motor_id: str,
    payload: dict[str, Any],
    *,
    run_id: str,
    out_dir: Path,
    timeout_s: int = DEFAULT_ENGINE_TIMEOUT_S,
) -> dict[str, Any]:
    script = ENGINES_DIR / f"{motor_id}.py"
    if not script.is_file():
        return {
            "schema_version": SCHEMA_VERSION,
            "motor_id": motor_id,
            "motor_version": "0.0.0",
            "run_id": run_id,
            "deterministico": True,
            "status": "ERRO_EXECUCAO",
            "timestamp": utc_now_iso(),
            "artefato_alvo": None,
            "hash_artefato": None,
            "metricas": {},
            "resultados": {"error": f"Script do motor não encontrado: {script.name}"},
            "achados": [],
            "limitacoes": [],
        }

    in_path = out_dir / f"input_{motor_id}.json"
    out_path = out_dir / f"output_{motor_id}.json"
    in_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    proc = subprocess.run(
        [sys.executable, str(script), "--input", str(in_path), "--out", str(out_path), "--run-id", run_id],
        capture_output=True,
        text=True,
        timeout=timeout_s,
        check=False,
    )
    if proc.returncode == 0 and out_path.is_file():
        return json.loads(out_path.read_text(encoding="utf-8"))

    return {
        "schema_version": SCHEMA_VERSION,
        "motor_id": motor_id,
        "motor_version": "0.0.0",
        "run_id": run_id,
        "deterministico": True,
        "status": "ERRO_EXECUCAO",
        "timestamp": utc_now_iso(),
        "artefato_alvo": str(in_path),
        "hash_artefato": None,
        "metricas": {},
        "resultados": {"error": (proc.stderr or proc.stdout or f"returncode={proc.returncode}").strip()},
        "achados": [],
        "limitacoes": [],
    }


def run_campaign(
    *,
    run_id: str,
    out_dir: Path | str,
    artefato_alvo: str | Path | None = None,
    profile_name: str | None = None,
    engine_jobs: list[dict[str, Any]] | None = None,
    precomputed_outputs: list[dict[str, Any]] | None = None,
    historico_iteracoes: list[dict[str, Any]] | None = None,
    max_iterations: int = 4,
    timeout_s: int = DEFAULT_ENGINE_TIMEOUT_S,
) -> dict[str, Any]:
    """Executa o pipeline determinístico completo e grava artefatos em out_dir."""
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    profile_data: dict[str, Any] = {}
    expected_motors: list[str] = []
    expected_gates: list[str] = []
    if profile_name:
        profile_data = load_profile(profile_name)
        expected_motors = list(profile_data.get("motores_obrigatorios") or [])
        expected_gates = list(profile_data.get("portoes_obrigatorios") or [])

    artefato_hash: str | None = None
    artefato_str: str | None = str(artefato_alvo) if artefato_alvo is not None else None
    if artefato_alvo is not None and Path(artefato_alvo).is_file():
        artefato_hash = sha256_file(Path(artefato_alvo))

    motor_outputs: list[dict[str, Any]] = list(precomputed_outputs or [])
    for job in engine_jobs or []:
        m_id = str(job["motor_id"])
        payload = job.get("payload", {})
        res = _run_engine_subprocess(m_id, payload, run_id=run_id, out_dir=out_path, timeout_s=timeout_s)
        motor_outputs.append(res)

    if not expected_motors:
        expected_motors = sorted({str(o.get("motor_id")) for o in motor_outputs if isinstance(o, dict) and o.get("motor_id")})

    run_manifest = {
        "schema_version": SCHEMA_VERSION,
        "run_id": run_id,
        "orchestrator_version": ORCHESTRATOR_VERSION,
        "timestamp": utc_now_iso(),
        "profile": profile_name,
        "artefato_alvo": artefato_str,
        "hash_artefato": artefato_hash,
        "expected_motors": expected_motors,
        "expected_gates": expected_gates,
        "executed_motors": [o.get("motor_id") for o in motor_outputs if isinstance(o, dict)],
    }

    integracao_out = run_integracao(
        {"motor_outputs": motor_outputs, "run_manifest": run_manifest},
        run_id=run_id,
        artefato_alvo=artefato_str,
    )

    all_findings = []
    for o in motor_outputs:
        if isinstance(o, dict) and isinstance(o.get("achados"), list):
            all_findings.extend(o["achados"])
    all_findings.extend(integracao_out.get("achados") or [])

    history = list(historico_iteracoes or [])
    if not history:
        history = [{"iteracao": 1, "achados": all_findings}]

    meta_out = run_meta(
        {
            "run_manifest": run_manifest,
            "motor_outputs": motor_outputs + [integracao_out],
            "historico_iteracoes": history,
            "expected_motors": expected_motors,
            "expected_gates": expected_gates,
            "max_iterations": max_iterations,
        },
        run_id=run_id,
        artefato_alvo=artefato_str,
    )

    summary = sanitize_for_json(
        {
            "schema_version": SCHEMA_VERSION,
            "orchestrator_version": ORCHESTRATOR_VERSION,
            "run_id": run_id,
            "timestamp": utc_now_iso(),
            "run_manifest": run_manifest,
            "integracao": integracao_out,
            "meta": meta_out,
            "criterio_parada": meta_out["resultados"]["criterio_parada"],
            "motor_outputs_count": len(motor_outputs),
            "total_achados": len(all_findings) + len(meta_out.get("achados") or []),
        }
    )

    (out_path / "run_manifest.json").write_text(json.dumps(run_manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_path / "output_motor_integracao.json").write_text(json.dumps(integracao_out, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_path / "output_motor_meta.json").write_text(json.dumps(meta_out, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_path / "campaign_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Orquestrador determinístico da Revisão Hostil v8 (Fase 8).")
    parser.add_argument("--config", "-c", required=True, help="Arquivo JSON de configuração da campanha.")
    parser.add_argument("--out-dir", "-o", required=True, help="Diretório de saída dos artefatos.")
    parser.add_argument("--run-id", help="Sobrescreve o run_id da campanha.")
    args = parser.parse_args()

    cfg, _ = read_bounded_json(args.config, max_bytes=MAX_JSON_PAYLOAD_BYTES)
    if not isinstance(cfg, dict):
        print("Erro: config deve ser um objeto JSON.", file=sys.stderr)
        sys.exit(1)

    run_id = args.run_id or str(cfg.get("run_id") or f"RUN-{utc_now_iso().replace(':', '')}")
    summary = run_campaign(
        run_id=run_id,
        out_dir=args.out_dir,
        artefato_alvo=cfg.get("artefato_alvo"),
        profile_name=cfg.get("profile"),
        engine_jobs=cfg.get("engine_jobs"),
        precomputed_outputs=cfg.get("precomputed_outputs"),
        historico_iteracoes=cfg.get("historico_iteracoes"),
        max_iterations=int(cfg.get("max_iterations", 4)),
    )
    print(json.dumps(summary["criterio_parada"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
