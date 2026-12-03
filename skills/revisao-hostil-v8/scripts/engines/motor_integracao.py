#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Motor de integração e validação de contratos entre motores (Revisão Hostil v8 — Fase 8).

Responsabilidades determinísticas (catalogo_motores.yaml):
1. Validação de contratos JSON (schema_motor.json e, quando fornecido, run_manifest).
2. Detecção de duplicidades de achados e evidências incompatíveis entre motores.
3. Sinalização estruturada de conflitos entre motores (sem adjudicar mérito).
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from scripts.common import SCHEMA_VERSION
from scripts.common.evidence import create_evidence, create_finding, utc_now_iso
from scripts.common.schema_validator import SchemaValidator
from scripts.common.validation import MAX_JSON_PAYLOAD_BYTES, read_bounded_json, sanitize_for_json

MOTOR_ID = "motor_integracao"
MOTOR_VERSION = "0.1.0"

MAX_MOTOR_OUTPUTS = 200
MAX_FINDINGS_TOTAL = 5000
DEFAULT_NUMERIC_TOL = 1e-6


def _norm_str(value: Any) -> str:
    if value is None:
        return ""
    return " ".join(str(value).strip().lower().split())


def _values_incompatible(v1: Any, v2: Any, tol: float = DEFAULT_NUMERIC_TOL) -> bool:
    if v1 is None or v2 is None:
        return False
    if isinstance(v1, bool) or isinstance(v2, bool):
        return v1 is not v2
    if isinstance(v1, (int, float)) and isinstance(v2, (int, float)):
        if not (math.isfinite(v1) and math.isfinite(v2)):
            return True
        scale = max(1.0, abs(v1), abs(v2))
        return abs(v1 - v2) > tol * scale
    return _norm_str(v1) != _norm_str(v2)


def integrate_motors(
    motor_outputs: list[Any],
    *,
    run_manifest: dict[str, Any] | None = None,
    numeric_tol: float = DEFAULT_NUMERIC_TOL,
    schemas_dir: Path | str | None = None,
) -> dict[str, Any]:
    """Valida contratos, consolida saídas e sinaliza duplicidades e conflitos entre motores."""
    if not isinstance(motor_outputs, list):
        raise ValueError("motor_outputs deve ser uma lista de envelopes JSON de motores.")
    if len(motor_outputs) > MAX_MOTOR_OUTPUTS:
        raise ValueError(
            f"Número de saídas de motores ({len(motor_outputs)}) excede o limite ({MAX_MOTOR_OUTPUTS})."
        )
    if run_manifest is not None and not isinstance(run_manifest, dict):
        raise ValueError("run_manifest deve ser um objeto JSON (dict) ou null.")
    if not isinstance(numeric_tol, (int, float)) or isinstance(numeric_tol, bool) or not math.isfinite(numeric_tol) or numeric_tol < 0:
        raise ValueError("numeric_tol deve ser um número finito não negativo.")

    validator = SchemaValidator(schemas_dir=schemas_dir)
    manifest_errors: list[str] = []
    manifest_run_id: str | None = None
    if run_manifest is not None:
        manifest_run_id = run_manifest.get("run_id")
        try:
            manifest_errors = validator.validate(run_manifest, "schema_run_manifest.json")
        except FileNotFoundError:
            manifest_errors = []

    consolidado: list[dict[str, Any]] = []
    schema_violations: list[dict[str, Any]] = []
    duplicidades: list[dict[str, Any]] = []
    evidencias_incompativeis: list[dict[str, Any]] = []
    conflitos: list[dict[str, Any]] = []

    findings_by_id: dict[str, list[dict[str, Any]]] = defaultdict(list)
    findings_by_sig: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    findings_by_target: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    evidences_by_key: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    seen_run_ids: dict[str, list[str]] = defaultdict(list)
    total_findings = 0

    for idx, output in enumerate(motor_outputs):
        if not isinstance(output, dict):
            schema_violations.append(
                {
                    "index": idx,
                    "motor_id": f"<item_{idx}>",
                    "errors": ["<root>: saída de motor deve ser um objeto JSON (dict)."],
                }
            )
            consolidado.append(
                {
                    "index": idx,
                    "motor_id": f"<item_{idx}>",
                    "status": "INVALIDO",
                    "schema_valid": False,
                    "schema_errors_count": 1,
                    "achados_count": 0,
                }
            )
            continue

        m_id = str(output.get("motor_id") or f"<desconhecido_{idx}>")
        errors = validator.validate(output, "schema_motor.json")
        if errors:
            schema_violations.append({"index": idx, "motor_id": m_id, "errors": errors})

        m_run_id = output.get("run_id")
        if m_run_id is not None:
            seen_run_ids[str(m_run_id)].append(m_id)
            if manifest_run_id is not None and str(m_run_id) != str(manifest_run_id):
                conflitos.append(
                    {
                        "type": "run_id_mismatch_manifest",
                        "motor_id": m_id,
                        "expected_run_id": manifest_run_id,
                        "observed_run_id": m_run_id,
                        "detail": (
                            f"Motor '{m_id}' reporta run_id='{m_run_id}', "
                            f"divergente do run_manifest ('{manifest_run_id}')."
                        ),
                    }
                )

        raw_achados = output.get("achados")
        achados_list = raw_achados if isinstance(raw_achados, list) else []
        total_findings += len(achados_list)
        if total_findings > MAX_FINDINGS_TOTAL:
            raise ValueError(
                f"Total de achados ({total_findings}) excede o limite ({MAX_FINDINGS_TOTAL})."
            )

        consolidado.append(
            {
                "index": idx,
                "motor_id": m_id,
                "motor_version": output.get("motor_version"),
                "status": output.get("status"),
                "schema_valid": len(errors) == 0,
                "schema_errors_count": len(errors),
                "achados_count": len(achados_list),
            }
        )

        for ach in achados_list:
            if not isinstance(ach, dict):
                continue
            entry = {
                "motor_id": m_id,
                "id": ach.get("id"),
                "titulo": ach.get("titulo"),
                "categoria": ach.get("categoria"),
                "gravidade": ach.get("gravidade"),
                "estado": ach.get("estado"),
                "localizacao": ach.get("localizacao"),
            }
            if ach.get("id"):
                findings_by_id[str(ach["id"])].append(entry)

            sig = (
                _norm_str(ach.get("categoria")),
                _norm_str(ach.get("localizacao")),
                _norm_str(ach.get("titulo")),
            )
            if any(sig):
                findings_by_sig[sig].append(entry)

            target = (_norm_str(ach.get("localizacao")), _norm_str(ach.get("categoria")))
            if all(target):
                findings_by_target[target].append(entry)

            raw_evs = ach.get("evidencias")
            if isinstance(raw_evs, list):
                for ev in raw_evs:
                    if not isinstance(ev, dict):
                        continue
                    ev_key = (
                        _norm_str(ev.get("origem_arquivo")),
                        _norm_str(ev.get("localizacao")),
                        _norm_str(ev.get("objeto_id")),
                    )
                    if ev_key[0] and ev_key[1]:
                        evidences_by_key[ev_key].append(
                            {
                                "motor_id": m_id,
                                "finding_id": ach.get("id"),
                                "evidencia_id": ev.get("evidencia_id"),
                                "valor_observado": ev.get("valor_observado"),
                                "valor_calculado": ev.get("valor_calculado"),
                                "tolerancia": ev.get("tolerancia"),
                            }
                        )

    # 1. Conflito de run_id entre motores
    if len(seen_run_ids) > 1:
        conflitos.append(
            {
                "type": "run_id_divergence_between_motors",
                "run_ids": {k: sorted(set(v)) for k, v in sorted(seen_run_ids.items())},
                "detail": f"Motores apresentam múltiplos run_id distintos na mesma integração: {sorted(seen_run_ids.keys())}.",
            }
        )

    # 2. Duplicidade de ID de achado
    for fid, entries in sorted(findings_by_id.items()):
        if len(entries) > 1:
            motores = sorted({e["motor_id"] for e in entries})
            duplicidades.append(
                {
                    "type": "duplicate_finding_id",
                    "finding_id": fid,
                    "count": len(entries),
                    "motores": motores,
                    "detail": f"ID de achado '{fid}' aparece {len(entries)} vezes (motores: {', '.join(motores)}).",
                }
            )
            estados = sorted({str(e["estado"]) for e in entries if e.get("estado") is not None})
            gravidades = sorted({str(e["gravidade"]) for e in entries if e.get("gravidade") is not None})
            if len(estados) > 1 or len(gravidades) > 1:
                conflitos.append(
                    {
                        "type": "finding_id_state_or_severity_conflict",
                        "finding_id": fid,
                        "motores": motores,
                        "estados": estados,
                        "gravidades": gravidades,
                        "detail": (
                            f"Achado '{fid}' tem estado/gravidade conflitantes entre motores "
                            f"(estados={estados}, gravidades={gravidades})."
                        ),
                    }
                )

    # 3. Duplicidade por assinatura normalizada (categoria, localizacao, titulo) entre motores distintos
    for sig, entries in sorted(findings_by_sig.items()):
        motores = sorted({e["motor_id"] for e in entries})
        if len(motores) > 1:
            duplicidades.append(
                {
                    "type": "duplicate_finding_signature",
                    "categoria": sig[0],
                    "localizacao": sig[1],
                    "titulo": sig[2],
                    "finding_ids": sorted({str(e["id"]) for e in entries if e.get("id")}),
                    "motores": motores,
                    "detail": (
                        f"Achado equivalente reportado por múltiplos motores ({', '.join(motores)}) "
                        f"em '{sig[1]}' (categoria '{sig[0]}')."
                    ),
                }
            )

    # 4. Conflitos entre motores no mesmo alvo (localizacao, categoria)
    for target, entries in sorted(findings_by_target.items()):
        motores = sorted({e["motor_id"] for e in entries})
        if len(motores) < 2:
            continue
        estados = sorted({str(e["estado"]) for e in entries if e.get("estado") is not None})
        if "CONFIRMADO" in estados and any(st in {"REJEITADO", "NAO_VERIFICADO", "FORA_DE_ESCOPO"} for st in estados):
            conflitos.append(
                {
                    "type": "motor_status_conflict_same_target",
                    "localizacao": target[0],
                    "categoria": target[1],
                    "motores": motores,
                    "estados": estados,
                    "finding_ids": sorted({str(e["id"]) for e in entries if e.get("id")}),
                    "detail": (
                        f"Conflito entre motores ({', '.join(motores)}) para alvo '{target[0]}' "
                        f"(categoria '{target[1]}'): estados divergentes {estados}."
                    ),
                }
            )

    # 5. Evidências incompatíveis entre motores para a mesma (origem_arquivo, localizacao, objeto_id)
    for ev_key, ev_entries in sorted(evidences_by_key.items()):
        motores = sorted({e["motor_id"] for e in ev_entries})
        if len(motores) < 2:
            continue
        for field in ("valor_calculado", "valor_observado"):
            present = [e for e in ev_entries if e.get(field) is not None]
            if len(present) < 2:
                continue
            ref = present[0]
            divergent = [
                other
                for other in present[1:]
                if other["motor_id"] != ref["motor_id"]
                and _values_incompatible(
                    ref[field],
                    other[field],
                    tol=max(
                        numeric_tol,
                        ref.get("tolerancia") or 0.0,
                        other.get("tolerancia") or 0.0,
                    ),
                )
            ]
            if divergent:
                evidencias_incompativeis.append(
                    {
                        "type": f"incompatible_{field}",
                        "origem_arquivo": ev_key[0],
                        "localizacao": ev_key[1],
                        "objeto_id": ev_key[2] or None,
                        "field": field,
                        "reference": {"motor_id": ref["motor_id"], "value": ref[field], "evidencia_id": ref["evidencia_id"]},
                        "divergent": [
                            {"motor_id": d["motor_id"], "value": d[field], "evidencia_id": d["evidencia_id"]}
                            for d in divergent
                        ],
                        "detail": (
                            f"Evidência incompatível em '{ev_key[0]}' ({ev_key[1]}) para '{field}': "
                            f"{ref['motor_id']}={ref[field]!r} vs "
                            + ", ".join(f"{d['motor_id']}={d[field]!r}" for d in divergent)
                            + "."
                        ),
                    }
                )

    has_issues = bool(manifest_errors or schema_violations or duplicidades or evidencias_incompativeis or conflitos)
    return {
        "operation": "integrate_motors",
        "consolidado_motores": consolidado,
        "manifest_schema_errors": manifest_errors,
        "schema_violations": schema_violations,
        "duplicidades": duplicidades,
        "evidencias_incompativeis": evidencias_incompativeis,
        "conflitos": conflitos,
        "status": "discrepancy_detected" if has_issues else "ok",
    }


def run_motor(payload: Any, *, run_id: str | None = None, artefato_alvo: str | None = None) -> dict[str, Any]:
    inner = payload["payload"] if isinstance(payload, dict) and "payload" in payload and "motor_id" in payload else payload
    if not isinstance(inner, dict):
        return sanitize_for_json(
            {
                "schema_version": SCHEMA_VERSION,
                "motor_id": MOTOR_ID,
                "motor_version": MOTOR_VERSION,
                "run_id": run_id,
                "deterministico": True,
                "status": "ERRO_VALIDACAO",
                "timestamp": utc_now_iso(),
                "artefato_alvo": artefato_alvo,
                "hash_artefato": None,
                "metricas": {"motores_inspecionados": 0, "achados_emitidos": 0},
                "resultados": {"operation": "integrate_motors", "error": "Payload deve ser um objeto JSON."},
                "achados": [],
                "limitacoes": ["Entrada inválida: esperado objeto JSON com chave 'motor_outputs'."],
            }
        )

    motor_outputs = inner.get("motor_outputs", inner.get("saidas_motores"))
    run_manifest = inner.get("run_manifest")
    numeric_tol = inner.get("numeric_tol", DEFAULT_NUMERIC_TOL)

    try:
        res = integrate_motors(
            motor_outputs,
            run_manifest=run_manifest,
            numeric_tol=numeric_tol,
        )
    except ValueError as exc:
        return sanitize_for_json(
            {
                "schema_version": SCHEMA_VERSION,
                "motor_id": MOTOR_ID,
                "motor_version": MOTOR_VERSION,
                "run_id": run_id,
                "deterministico": True,
                "status": "ERRO_VALIDACAO",
                "timestamp": utc_now_iso(),
                "artefato_alvo": artefato_alvo,
                "hash_artefato": None,
                "metricas": {"motores_inspecionados": 0, "achados_emitidos": 0},
                "resultados": {"operation": "integrate_motors", "error": str(exc)},
                "achados": [],
                "limitacoes": ["Falha na validação da entrada do motor_integracao."],
            }
        )

    achados: list[dict[str, Any]] = []
    idx = 0

    if res["manifest_schema_errors"]:
        idx += 1
        detail = "run_manifest viola schema_run_manifest.json: " + "; ".join(res["manifest_schema_errors"])
        ev = create_evidence(f"EV-INT-{idx:03d}", "metadado", "run_manifest", "run_manifest", detail, motor_origem=MOTOR_ID)
        achados.append(
            create_finding(
                f"ACH-INT-{idx:03d}",
                "Violação de contrato no run_manifest",
                "integracao_schema_manifest",
                "CRITICO",
                "ALTA",
                "run_manifest",
                detail,
                [ev],
                estado="CONFIRMADO",
                portao="G08",
                origem_componente=MOTOR_ID,
            )
        )

    for viol in res["schema_violations"]:
        idx += 1
        detail = f"Motor '{viol['motor_id']}' viola schema_motor.json: " + "; ".join(viol["errors"])
        ev = create_evidence(f"EV-INT-{idx:03d}", "metadado", viol["motor_id"], f"motor_outputs[{viol['index']}]", detail, motor_origem=MOTOR_ID)
        achados.append(
            create_finding(
                f"ACH-INT-{idx:03d}",
                f"Violação de schema em '{viol['motor_id']}'",
                "integracao_schema_motor",
                "CRITICO",
                "ALTA",
                viol["motor_id"],
                detail,
                [ev],
                estado="CONFIRMADO",
                portao="G08",
                origem_componente=MOTOR_ID,
            )
        )

    for dup in res["duplicidades"]:
        idx += 1
        loc = dup.get("finding_id") or dup.get("localizacao") or "consolidado"
        grav = "MAIOR" if dup["type"] == "duplicate_finding_id" else "MODERADO"
        ev = create_evidence(f"EV-INT-{idx:03d}", "metadado", "consolidado_motores", str(loc), dup["detail"], motor_origem=MOTOR_ID)
        achados.append(
            create_finding(
                f"ACH-INT-{idx:03d}",
                f"Duplicidade detectada ({dup['type']})",
                f"integracao_{dup['type']}",
                grav,
                "ALTA",
                str(loc),
                dup["detail"],
                [ev],
                estado="CONFIRMADO",
                portao="G08",
                origem_componente=MOTOR_ID,
            )
        )

    for inc in res["evidencias_incompativeis"]:
        idx += 1
        loc = f"{inc['origem_arquivo']}::{inc['localizacao']}"
        ev = create_evidence(
            f"EV-INT-{idx:03d}",
            "metadado",
            inc["origem_arquivo"],
            inc["localizacao"],
            inc["detail"],
            valor_observado=inc["reference"]["value"],
            valor_calculado=inc["divergent"][0]["value"],
            motor_origem=MOTOR_ID,
        )
        achados.append(
            create_finding(
                f"ACH-INT-{idx:03d}",
                f"Evidência incompatível entre motores ({inc['field']})",
                "integracao_evidencia_incompativel",
                "CRITICO",
                "ALTA",
                loc,
                inc["detail"],
                [ev],
                estado="CONFIRMADO",
                portao="G08",
                origem_componente=MOTOR_ID,
            )
        )

    for conf in res["conflitos"]:
        idx += 1
        loc = conf.get("finding_id") or conf.get("localizacao") or conf.get("motor_id") or "consolidado"
        ev = create_evidence(f"EV-INT-{idx:03d}", "metadado", "consolidado_motores", str(loc), conf["detail"], motor_origem=MOTOR_ID)
        achados.append(
            create_finding(
                f"ACH-INT-{idx:03d}",
                f"Conflito entre motores ({conf['type']})",
                f"integracao_{conf['type']}",
                "MAIOR",
                "ALTA",
                str(loc),
                conf["detail"],
                [ev],
                estado="CONFIRMADO",
                portao="G08",
                origem_componente=MOTOR_ID,
            )
        )

    return sanitize_for_json(
        {
            "schema_version": SCHEMA_VERSION,
            "motor_id": MOTOR_ID,
            "motor_version": MOTOR_VERSION,
            "run_id": run_id,
            "deterministico": True,
            "status": "COM_ACHADOS" if achados else "OK",
            "timestamp": utc_now_iso(),
            "artefato_alvo": artefato_alvo,
            "hash_artefato": None,
            "metricas": {
                "motores_inspecionados": len(res["consolidado_motores"]),
                "violacoes_schema": len(res["schema_violations"]) + len(res["manifest_schema_errors"]),
                "duplicidades": len(res["duplicidades"]),
                "evidencias_incompativeis": len(res["evidencias_incompativeis"]),
                "conflitos": len(res["conflitos"]),
                "achados_emitidos": len(achados),
            },
            "resultados": res,
            "achados": achados,
            "limitacoes": [
                "O motor_integracao apenas valida contratos e sinaliza duplicidades/conflitos; adjudicação de mérito científico pertence à banca/adjudicador."
            ],
        }
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Motor de integração entre motores (Revisão Hostil v8 — Fase 8).")
    parser.add_argument("--input", "-i", help="Arquivo JSON de entrada (se omitido, lê de stdin).")
    parser.add_argument("--out", "-o", help="Arquivo JSON de saída (se omitido, imprime em stdout).")
    parser.add_argument("--run-id", help="Identificador opcional da campanha.")
    args = parser.parse_args()

    try:
        source = args.input if args.input else sys.stdin
        req, artefato = read_bounded_json(source, max_bytes=MAX_JSON_PAYLOAD_BYTES)
        out = run_motor(req, run_id=args.run_id, artefato_alvo=artefato)
        text = json.dumps(out, ensure_ascii=False, indent=2, allow_nan=False)
        if args.out:
            out_path = Path(args.out)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(text, encoding="utf-8")
        else:
            print(text)
    except Exception as exc:
        err = {
            "schema_version": SCHEMA_VERSION,
            "motor_id": MOTOR_ID,
            "motor_version": MOTOR_VERSION,
            "run_id": args.run_id,
            "deterministico": True,
            "status": "ERRO_EXECUCAO",
            "timestamp": utc_now_iso(),
            "artefato_alvo": args.input,
            "hash_artefato": None,
            "metricas": {},
            "resultados": {"error": str(exc)},
            "achados": [],
            "limitacoes": [],
        }
        print(json.dumps(err, ensure_ascii=False, indent=2), file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
