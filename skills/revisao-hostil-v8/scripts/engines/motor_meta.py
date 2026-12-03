#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Motor de metaauditoria da campanha (Revisão Hostil v8 — Fase 8).

Responsabilidades determinísticas (catalogo_motores.yaml):
1. Auditoria de execução de motores esperados e portões.
2. Verificação de desaparecimento silencioso de achados entre iterações.
3. Verificação de redundância/estagnação e avaliação determinística do critério de parada.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from scripts.common import SCHEMA_VERSION
from scripts.common.evidence import ESTADOS_ABERTOS, create_evidence, create_finding, utc_now_iso
from scripts.common.validation import MAX_JSON_PAYLOAD_BYTES, read_bounded_json, sanitize_for_json

MOTOR_ID = "motor_meta"
MOTOR_VERSION = "0.1.0"

DEFAULT_MAX_ITERATIONS = 4
MAX_ITERATIONS_LIMIT = 50
TERMINAL_STATES = {"FECHADO", "REJEITADO", "FORA_DE_ESCOPO"}
BLOCKING_SEVERITIES = {"CRITICO", "MAIOR"}


def audit_meta(
    *,
    run_manifest: dict[str, Any] | None = None,
    motor_outputs: list[Any] | None = None,
    historico_iteracoes: list[Any] | None = None,
    expected_motors: list[str] | None = None,
    expected_gates: list[str] | None = None,
    max_iterations: int = DEFAULT_MAX_ITERATIONS,
) -> dict[str, Any]:
    """Executa metaauditoria determinística de cobertura, rastreabilidade e parada."""
    if run_manifest is not None and not isinstance(run_manifest, dict):
        raise ValueError("run_manifest deve ser um objeto JSON (dict) ou null.")
    if motor_outputs is not None and not isinstance(motor_outputs, list):
        raise ValueError("motor_outputs deve ser uma lista.")
    if historico_iteracoes is not None and not isinstance(historico_iteracoes, list):
        raise ValueError("historico_iteracoes deve ser uma lista.")
    if not isinstance(max_iterations, int) or isinstance(max_iterations, bool) or not (1 <= max_iterations <= MAX_ITERATIONS_LIMIT):
        raise ValueError(f"max_iterations deve ser inteiro entre 1 e {MAX_ITERATIONS_LIMIT}.")

    manifest = run_manifest or {}
    outputs = motor_outputs or []
    history = historico_iteracoes or []

    exp_motors = list(expected_motors) if expected_motors is not None else list(manifest.get("expected_motors") or manifest.get("motores_esperados") or [])
    exp_gates = list(expected_gates) if expected_gates is not None else list(manifest.get("expected_gates") or manifest.get("portoes_esperados") or [])

    executed_motors: dict[str, str] = {}
    covered_gates: set[str] = set()
    open_blocking_findings: list[dict[str, Any]] = []
    failed_motors: list[dict[str, Any]] = []

    for out in outputs:
        if not isinstance(out, dict):
            continue
        m_id = str(out.get("motor_id") or "")
        st = str(out.get("status") or "")
        if m_id:
            executed_motors[m_id] = st
            if st in {"ERRO_VALIDACAO", "ERRO_EXECUCAO"}:
                failed_motors.append({"motor_id": m_id, "status": st})
        for ach in out.get("achados") or []:
            if not isinstance(ach, dict):
                continue
            if ach.get("portao"):
                covered_gates.add(str(ach["portao"]))
            if ach.get("estado") in ESTADOS_ABERTOS and ach.get("gravidade") in BLOCKING_SEVERITIES:
                open_blocking_findings.append(
                    {
                        "id": ach.get("id"),
                        "motor_id": m_id,
                        "gravidade": ach.get("gravidade"),
                        "estado": ach.get("estado"),
                    }
                )

    for g in manifest.get("portoes_verificados") or manifest.get("verified_gates") or []:
        covered_gates.add(str(g))

    missing_motors = sorted(m for m in exp_motors if m not in executed_motors)
    missing_gates = sorted(g for g in exp_gates if g not in covered_gates)

    # Verificação de desaparecimento silencioso e fechamento sem reauditoria entre iterações
    disappeared_findings: list[dict[str, Any]] = []
    improper_closures: list[dict[str, Any]] = []
    redundant_transitions: list[dict[str, Any]] = []

    prev_map: dict[str, dict[str, Any]] | None = None
    prev_iter_label: Any = None
    for idx, it in enumerate(history):
        if not isinstance(it, dict):
            continue
        iter_label = it.get("iteracao", idx + 1)
        curr_map: dict[str, dict[str, Any]] = {}
        for ach in it.get("achados") or []:
            if not isinstance(ach, dict) or not ach.get("id"):
                continue
            fid = str(ach["id"])
            curr_map[fid] = ach
            if ach.get("estado") == "FECHADO":
                hist_est = ach.get("historico_estados")
                if isinstance(hist_est, list) and hist_est:
                    last_tr = hist_est[-1]
                    if isinstance(last_tr, dict) and last_tr.get("para") == "FECHADO" and not last_tr.get("reauditado"):
                        improper_closures.append(
                            {
                                "finding_id": fid,
                                "iteracao": iter_label,
                                "detail": f"Achado '{fid}' marcado como FECHADO na iteração {iter_label} sem reauditado=True.",
                            }
                        )

        if prev_map is not None:
            for fid, prev_ach in sorted(prev_map.items()):
                prev_state = prev_ach.get("estado")
                if prev_state in ESTADOS_ABERTOS and fid not in curr_map:
                    disappeared_findings.append(
                        {
                            "finding_id": fid,
                            "from_iteration": prev_iter_label,
                            "to_iteration": iter_label,
                            "previous_state": prev_state,
                            "detail": (
                                f"Achado '{fid}' (estado '{prev_state}' na iteração {prev_iter_label}) "
                                f"desapareceu silenciosamente na iteração {iter_label}."
                            ),
                        }
                    )

            prev_sig = {fid: a.get("estado") for fid, a in prev_map.items()}
            curr_sig = {fid: a.get("estado") for fid, a in curr_map.items()}
            if prev_sig == curr_sig:
                redundant_transitions.append(
                    {
                        "from_iteration": prev_iter_label,
                        "to_iteration": iter_label,
                        "detail": (
                            f"Iteração {iter_label} é redundante em relação à iteração {prev_iter_label} "
                            f"(mesmos achados e estados)."
                        ),
                    }
                )

        prev_map = curr_map
        prev_iter_label = iter_label

    # Avaliação determinística do critério de parada
    iter_count = len(history)
    if missing_motors or failed_motors or disappeared_findings or improper_closures:
        stop_decision = "BLOQUEADO_PROCESSO"
        stop_reason = "Há falhas de cobertura, motores com erro ou violações de rastreabilidade."
    elif not open_blocking_findings:
        stop_decision = "PARAR_APROVADO"
        stop_reason = "Sem achados críticos/maiores em aberto e sem falhas de processo."
    elif iter_count >= max_iterations:
        stop_decision = "PARAR_LIMITE_ITERACOES"
        stop_reason = f"Limite de iterações atingido ({iter_count}/{max_iterations}) com achados bloqueantes em aberto."
    elif redundant_transitions:
        stop_decision = "PARAR_ESTAGNADO"
        stop_reason = "Iterações consecutivas sem alteração de achados/estados."
    else:
        stop_decision = "CONTINUAR"
        stop_reason = f"Restam {len(open_blocking_findings)} achado(s) crítico(s)/maior(es) em aberto dentro do limite de iterações."

    has_issues = bool(missing_motors or missing_gates or failed_motors or disappeared_findings or improper_closures or redundant_transitions)
    return {
        "operation": "audit_meta",
        "cobertura": {
            "motores_esperados": len(exp_motors),
            "motores_executados": len(executed_motors),
            "motores_ausentes": missing_motors,
            "motores_com_erro": failed_motors,
            "portoes_esperados": len(exp_gates),
            "portoes_ausentes": missing_gates,
        },
        "rastreabilidade": {
            "achados_desaparecidos": disappeared_findings,
            "fechamentos_indevidos": improper_closures,
            "transicoes_redundantes": redundant_transitions,
        },
        "criterio_parada": {
            "decisao": stop_decision,
            "motivo": stop_reason,
            "iteracoes_registradas": iter_count,
            "max_iterations": max_iterations,
            "achados_bloqueantes_abertos": len(open_blocking_findings),
        },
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
                "metricas": {},
                "resultados": {"operation": "audit_meta", "error": "Payload deve ser um objeto JSON."},
                "achados": [],
                "limitacoes": ["Entrada inválida para motor_meta."],
            }
        )

    try:
        res = audit_meta(
            run_manifest=inner.get("run_manifest"),
            motor_outputs=inner.get("motor_outputs", inner.get("saidas_motores")),
            historico_iteracoes=inner.get("historico_iteracoes"),
            expected_motors=inner.get("expected_motors"),
            expected_gates=inner.get("expected_gates"),
            max_iterations=inner.get("max_iterations", DEFAULT_MAX_ITERATIONS),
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
                "metricas": {},
                "resultados": {"operation": "audit_meta", "error": str(exc)},
                "achados": [],
                "limitacoes": ["Falha na validação da entrada do motor_meta."],
            }
        )

    achados: list[dict[str, Any]] = []
    idx = 0

    for m in res["cobertura"]["motores_ausentes"]:
        idx += 1
        detail = f"Motor esperado '{m}' não foi executado na campanha."
        ev = create_evidence(f"EV-META-{idx:03d}", "metadado", "run_manifest", m, detail, motor_origem=MOTOR_ID)
        achados.append(
            create_finding(
                f"ACH-META-{idx:03d}",
                f"Motor obrigatório ausente ({m})",
                "meta_motor_ausente",
                "CRITICO",
                "ALTA",
                m,
                detail,
                [ev],
                estado="CONFIRMADO",
                portao="G10",
                origem_componente=MOTOR_ID,
            )
        )

    for fm in res["cobertura"]["motores_com_erro"]:
        idx += 1
        detail = f"Motor '{fm['motor_id']}' encerrou com status '{fm['status']}'."
        ev = create_evidence(f"EV-META-{idx:03d}", "metadado", fm["motor_id"], "status", detail, motor_origem=MOTOR_ID)
        achados.append(
            create_finding(
                f"ACH-META-{idx:03d}",
                f"Falha de execução em motor ({fm['motor_id']})",
                "meta_motor_falha",
                "CRITICO",
                "ALTA",
                fm["motor_id"],
                detail,
                [ev],
                estado="CONFIRMADO",
                portao="G10",
                origem_componente=MOTOR_ID,
            )
        )

    for g in res["cobertura"]["portoes_ausentes"]:
        idx += 1
        detail = f"Portão esperado '{g}' não foi coberto/verificado na campanha."
        ev = create_evidence(f"EV-META-{idx:03d}", "metadado", "run_manifest", g, detail, motor_origem=MOTOR_ID)
        achados.append(
            create_finding(
                f"ACH-META-{idx:03d}",
                f"Portão esperado não coberto ({g})",
                "meta_portao_ausente",
                "MAIOR",
                "ALTA",
                g,
                detail,
                [ev],
                estado="CONFIRMADO",
                portao="G10",
                origem_componente=MOTOR_ID,
            )
        )

    for disp in res["rastreabilidade"]["achados_desaparecidos"]:
        idx += 1
        ev = create_evidence(f"EV-META-{idx:03d}", "metadado", "historico_iteracoes", disp["finding_id"], disp["detail"], motor_origem=MOTOR_ID)
        achados.append(
            create_finding(
                f"ACH-META-{idx:03d}",
                f"Desaparecimento silencioso de achado ({disp['finding_id']})",
                "meta_desaparecimento_achado",
                "CRITICO",
                "ALTA",
                disp["finding_id"],
                disp["detail"],
                [ev],
                estado="CONFIRMADO",
                portao="G10",
                origem_componente=MOTOR_ID,
            )
        )

    for imp in res["rastreabilidade"]["fechamentos_indevidos"]:
        idx += 1
        ev = create_evidence(f"EV-META-{idx:03d}", "metadado", "historico_iteracoes", imp["finding_id"], imp["detail"], motor_origem=MOTOR_ID)
        achados.append(
            create_finding(
                f"ACH-META-{idx:03d}",
                f"Fechamento de achado sem reauditoria ({imp['finding_id']})",
                "meta_fechamento_sem_reauditoria",
                "CRITICO",
                "ALTA",
                imp["finding_id"],
                imp["detail"],
                [ev],
                estado="CONFIRMADO",
                portao="G10",
                origem_componente=MOTOR_ID,
            )
        )

    for red in res["rastreabilidade"]["transicoes_redundantes"]:
        idx += 1
        loc = f"iter_{red['from_iteration']}_to_{red['to_iteration']}"
        ev = create_evidence(f"EV-META-{idx:03d}", "metadado", "historico_iteracoes", loc, red["detail"], motor_origem=MOTOR_ID)
        achados.append(
            create_finding(
                f"ACH-META-{idx:03d}",
                "Iteração redundante detectada",
                "meta_iteracao_redundante",
                "MODERADO",
                "ALTA",
                loc,
                red["detail"],
                [ev],
                estado="CONFIRMADO",
                portao="G10",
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
                "motores_ausentes": len(res["cobertura"]["motores_ausentes"]),
                "motores_com_erro": len(res["cobertura"]["motores_com_erro"]),
                "portoes_ausentes": len(res["cobertura"]["portoes_ausentes"]),
                "achados_desaparecidos": len(res["rastreabilidade"]["achados_desaparecidos"]),
                "fechamentos_indevidos": len(res["rastreabilidade"]["fechamentos_indevidos"]),
                "transicoes_redundantes": len(res["rastreabilidade"]["transicoes_redundantes"]),
                "achados_emitidos": len(achados),
            },
            "resultados": res,
            "achados": achados,
            "limitacoes": [
                "O motor_meta audita cobertura, rastreabilidade de estados e critério de parada; avaliação de profundidade científica pertence ao auditor_meta."
            ],
        }
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Motor de metaauditoria (Revisão Hostil v8 — Fase 8).")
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
