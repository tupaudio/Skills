#!/usr/bin/env python3
"""Correção da auditoria B5 (Passos 2 a 7) sem alterar textos já extraídos nem PROTOCOLO.md."""
from __future__ import annotations

import concurrent.futures
import hashlib
import json
import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
TEXTOS_DIR = ROOT / "textos"
AUDIT_JSON = ROOT / "auditoria_b5.json"

HEADERS = {
    "User-Agent": "RevisaoHostilBenchmarkAudit/0.4 (mailto:audit@example.org)",
    "Accept": "application/json, application/xml, text/html;q=0.9, */*;q=0.8",
}

STEP2_IDS = ["D02", "D04", "D05", "D09", "D12", "D13", "D18", "D25", "D28"]
STEP3_IDS = ["D22", "D23", "D26", "D29", "D30", "C03", "C05", "C06", "C08", "C10", "C25", "C26", "C27", "C28", "C29", "C30"]
STEP4_IDS = ["C16", "C17", "C18"]
STEP5_IDS = ["D01", "D07", "D10", "D11", "D17", "D20", "D21", "D25", "D28", "C01", "C02"]

ERRATA_URLS = {
    "D02": "https://pmc.ncbi.nlm.nih.gov/articles/PMC13059310/",
    "D04": "https://pmc.ncbi.nlm.nih.gov/articles/PMC13393531/",
    "D05": "https://pmc.ncbi.nlm.nih.gov/articles/PMC13132340/",
    "D09": "https://pmc.ncbi.nlm.nih.gov/articles/PMC13272740/",
    "D12": "https://pmc.ncbi.nlm.nih.gov/articles/PMC13661591/",
    "D13": "https://pmc.ncbi.nlm.nih.gov/articles/PMC13085003/",
    "D18": "https://pmc.ncbi.nlm.nih.gov/articles/PMC13255801/",
    "D25": "https://www.mdpi.com/1424-8220/26/23/7468",
    "D28": "https://www.mdpi.com/1996-1944/19/23/5042",
}


def http_get(url: str, timeout: int = 12) -> tuple[int, str]:
    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except Exception as e:
        return -1, str(e)


def xml_to_text(xml_str: str) -> str:
    try:
        root = ET.fromstring(xml_str)
    except Exception:
        return ""
    lines: list[str] = []
    for elem in root.iter():
        tag = elem.tag.split("}")[-1] if "}" in elem.tag else elem.tag
        if tag in ("article-title", "title", "p", "caption", "label", "tr"):
            txt = " ".join("".join(elem.itertext()).split())
            if txt:
                lines.append(txt)
    return "\n".join(lines)


def check_step2(rec: dict[str, Any]) -> dict[str, Any]:
    rid = rec["id"]
    doi = rec["doi"]
    eurl = ERRATA_URLS[rid]
    m = re.search(r"(PMC\d+)", eurl, re.I)
    source = None
    confirmed = False
    err_doi = None
    err_title = None

    # 1. Check Crossref on article DOI for updated-by
    c, b = http_get(f"https://api.crossref.org/works/{urllib.parse.quote(doi, safe='')}")
    if c == 200:
        msg = json.loads(b).get("message", {})
        for u in msg.get("updated-by") or []:
            utype = str(u.get("type", "")).lower()
            ulabel = str(u.get("label", "")).lower()
            if any(w in utype + " " + ulabel for w in ("correct", "errat", "corrig")):
                err_doi = u.get("DOI")
                confirmed = True
                source = f"Crossref updated-by ({u.get('type')}: {err_doi})"
                break

    # 2. Check Europe PMC by errata PMCID if available
    if m and not confirmed:
        pmcid = m.group(1).upper()
        ec, eb = http_get(f"https://www.ebi.ac.uk/europepmc/webservices/rest/search?query=PMCID:{pmcid}&format=json&resultType=core")
        if ec == 200:
            hits = json.loads(eb).get("resultList", {}).get("result", [])
            if hits:
                h0 = hits[0]
                err_title = h0.get("title", "")
                err_doi = h0.get("doi")
                if any(w in err_title.lower() for w in ("correct", "errat", "corrig")):
                    confirmed = True
                    source = f"EuropePMC {pmcid} (doi={err_doi})"

    # 3. For MDPI (D25, D28), try Crossref search for Correction + MDPI DOI
    if not confirmed and "mdpi.com" in eurl:
        # Derive MDPI errata DOI if possible: e.g. 1424-8220/26/23/7468 -> 10.3390/s26237468
        if rid == "D25":
            cand_doi = "10.3390/s26237468"
        elif rid == "D28":
            cand_doi = "10.3390/ma19235042"
        else:
            cand_doi = None
        if cand_doi:
            cc, cb = http_get(f"https://api.crossref.org/works/{urllib.parse.quote(cand_doi, safe='')}")
            if cc == 200:
                m2 = json.loads(cb).get("message", {})
                t2 = (m2.get("title") or [""])[0]
                if any(w in t2.lower() for w in ("correct", "errat", "corrig")):
                    confirmed = True
                    err_doi = cand_doi
                    err_title = t2
                    source = f"Crossref {cand_doi}"

    rec["step2_errata_confirmed"] = confirmed
    rec["step2_errata_source"] = source or "nao_confirmada"
    rec["step2_errata_doi"] = err_doi
    rec["status_b5"] = "ok" if confirmed else "errata_nao_verificada"
    return {"id": rid, "doi": doi, "confirmed": confirmed, "status": rec["status_b5"], "source": rec["step2_errata_source"]}


def check_step3(rec: dict[str, Any]) -> dict[str, Any]:
    rid = rec["id"]
    doi = rec["doi"]
    # Retry Crossref if needed
    if rec.get("crossref_http") != 200:
        cc, cb = http_get(f"https://api.crossref.org/works/{urllib.parse.quote(doi, safe='')}")
        rec["crossref_http"] = cc
        if cc == 200 and rec["grupo"] == "controle":
            msg = json.loads(cb).get("message", {})
            ups = msg.get("updated-by") or []
            rec["errata_check"] = f"ALERTA: updated-by={len(ups)}" if ups else "sem_errata_crossref_epmc"

    # Retry Europe PMC fullTextXML if no .txt yet
    out_path = TEXTOS_DIR / f"{rid}.txt"
    note = "ja_extraido"
    if not out_path.is_file():
        pmcid = rec.get("pmcid")
        if not pmcid:
            ec, eb = http_get(f"https://www.ebi.ac.uk/europepmc/webservices/rest/search?query=DOI:%22{urllib.parse.quote(doi)}%22&format=json&resultType=core")
            if ec == 200:
                hits = json.loads(eb).get("resultList", {}).get("result", [])
                if hits and hits[0].get("pmcid"):
                    pmcid = hits[0]["pmcid"]
                    rec["pmcid"] = pmcid
        if pmcid:
            xc, xb = http_get(f"https://www.ebi.ac.uk/europepmc/webservices/rest/{pmcid}/fullTextXML")
            if xc == 200 and "<article" in xb:
                txt = xml_to_text(xb)
                if len(txt) > 200:
                    out_path.write_text(txt, encoding="utf-8")
                    rec["text_source"] = f"epmc_xml:{pmcid}"
                    rec["txt_lines"] = len(txt.splitlines())
                    rec["txt_sha256"] = hashlib.sha256(out_path.read_bytes()).hexdigest()
                    note = f"resolvido_epmc_xml:{pmcid}"
                else:
                    note = f"epmc_xml_curto:{pmcid}"
            else:
                note = f"epmc_xml_http_{xc}"
        else:
            note = "bloqueado_http_403_sem_pmcid"
    rec["step3_note"] = note
    return {"id": rid, "doi": doi, "cr": rec["crossref_http"], "pmcid": rec.get("pmcid"), "txt_ok": bool(rec.get("txt_sha256")), "note": note}


def check_step4(rec: dict[str, Any]) -> dict[str, Any]:
    rid = rec["id"]
    doi = rec["doi"]
    c, b = http_get(f"https://api.crossref.org/works/{urllib.parse.quote(doi, safe='')}")
    updates_detail = []
    is_errata = False
    if c == 200:
        msg = json.loads(b).get("message", {})
        for u in msg.get("updated-by") or []:
            utype = str(u.get("type", ""))
            ulabel = str(u.get("label", ""))
            udoi = str(u.get("DOI", ""))
            updates_detail.append({"type": utype, "label": ulabel, "DOI": udoi})
            if any(w in (utype + " " + ulabel).lower() for w in ("correct", "errat", "retract", "corrig")):
                is_errata = True
    if is_errata:
        rec["status_b5"] = "controle_com_errata"
    elif updates_detail:
        rec["status_b5"] = "ok_update_nao_errata"
    else:
        rec["status_b5"] = "suspenso"
    rec["step4_updates"] = updates_detail
    return {"id": rid, "doi": doi, "status": rec["status_b5"], "updates": updates_detail}


def build_pool(existing_dois: set[str]) -> tuple[int, int]:
    q_def = 'OPEN_ACCESS:Y AND PUB_YEAR:2026 AND (PUB_TYPE:"Published Erratum" OR TITLE:"Correction:")'
    q_ctl = 'OPEN_ACCESS:Y AND PUB_YEAR:[2022 TO 2024] AND NOT HAS_ERRATUM:Y AND (TITLE:"randomized" OR TITLE:"regression")'

    def fetch_epmc(q: str, n: int = 25) -> list[dict[str, Any]]:
        url = f"https://www.ebi.ac.uk/europepmc/webservices/rest/search?query={urllib.parse.quote(q)}&format=json&pageSize={n}&resultType=core"
        c, b = http_get(url)
        if c != 200:
            return []
        return json.loads(b).get("resultList", {}).get("result", [])

    raw_def = fetch_epmc(q_def, 25)
    raw_ctl = fetch_epmc(q_ctl, 25)

    def_cands = []
    for h in raw_def:
        doi = (h.get("doi") or "").strip()
        pmcid = h.get("pmcid") or ""
        if not doi or doi.lower() in existing_dois or not pmcid:
            continue
        def_cands.append({
            "doi": doi,
            "journal": h.get("journalTitle", ""),
            "date": h.get("firstPublicationDate", ""),
            "url": f"https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/",
            "title": (h.get("title") or "")[:120],
            "status": "candidato_epmc_oa_2026_nao_selecionado",
        })
        if len(def_cands) >= 15:
            break

    ctl_cands = []
    for h in raw_ctl:
        doi = (h.get("doi") or "").strip()
        pmcid = h.get("pmcid") or ""
        if not doi or doi.lower() in existing_dois or not pmcid:
            continue
        ctl_cands.append({
            "doi": doi,
            "journal": h.get("journalTitle", ""),
            "date": h.get("firstPublicationDate", ""),
            "url": f"https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/",
            "status": "candidato_epmc_oa_2022_2024_sem_errata_epmc_nao_selecionado",
        })
        if len(ctl_cands) >= 15:
            break

    lines = [
        "# Pool de Substitutos Candidatos (B5 — Sem Seleção)",
        "",
        "- **Data da consulta:** 2026-11-28",
        "- **Nota:** lista ordenada por ordem de retorno da API Europe PMC, sem seleção nem inclusão no corpus oficial.",
        f"- **Consulta defeitos (erratas 2026 OA):** `{q_def}`",
        f"- **Consulta controles (2022–2024 OA sem errata no Europe PMC):** `{q_ctl}`",
        "",
        "## Candidatos a Defeito (Erratas 2026)",
        "",
        "| # | DOI | Periódico | Data | URL | Status de verificação |",
        "|---:|---|---|---|---|---|",
    ]
    for i, c in enumerate(def_cands, 1):
        lines.append(f"| {i} | `{c['doi']}` | {c['journal']} | {c['date']} | {c['url']} | {c['status']} |")

    lines += [
        "",
        "## Candidatos a Controle (até 31/12/2024)",
        "",
        "| # | DOI | Periódico | Data | URL | Status de verificação |",
        "|---:|---|---|---|---|---|",
    ]
    for i, c in enumerate(ctl_cands, 1):
        lines.append(f"| {i} | `{c['doi']}` | {c['journal']} | {c['date']} | {c['url']} | {c['status']} |")

    (ROOT / "pool_substitutos_candidatos.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(def_cands), len(ctl_cands)


def main() -> None:
    data = json.loads(AUDIT_JSON.read_text(encoding="utf-8"))
    by_id = {r["id"]: r for r in data}

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        s2_futs = [ex.submit(check_step2, by_id[i]) for i in STEP2_IDS]
        s3_futs = [ex.submit(check_step3, by_id[i]) for i in STEP3_IDS]
        s4_futs = [ex.submit(check_step4, by_id[i]) for i in STEP4_IDS]
        s2 = [f.result() for f in s2_futs]
        s3 = [f.result() for f in s3_futs]
        s4 = [f.result() for f in s4_futs]

    AUDIT_JSON.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    # Step 6: update DECLARACAO_SELECAO_B5.md
    decl_path = ROOT / "DECLARACAO_SELECAO_B5.md"
    old_decl = decl_path.read_text(encoding="utf-8")
    new_decl = re.sub(
        r"- \*\*Método de seleção:\*\* .*",
        "- **Método de seleção:** [PENDENTE: método de seleção a ser descrito pelo pesquisador]",
        old_decl,
    )
    new_decl = re.sub(
        r"- \*\*Declaração do pesquisador .*",
        "- **Declaração do pesquisador:** [PENDENTE: confirmação do pesquisador]",
        new_decl,
    )
    decl_path.write_text(new_decl, encoding="utf-8")

    # Step 7: candidate pool
    existing = {r["doi"].lower() for r in data}
    n_def_pool, n_ctl_pool = build_pool(existing)

    print("=== STEP 2 ===")
    for x in s2:
        print(json.dumps(x, ensure_ascii=False))
    print("=== STEP 3 ===")
    for x in s3:
        print(json.dumps(x, ensure_ascii=False))
    print("=== STEP 4 ===")
    for x in s4:
        print(json.dumps(x, ensure_ascii=False))
    print("=== STEP 5 ===")
    for sid in STEP5_IDS:
        p = TEXTOS_DIR / f"{sid}.txt"
        txt = p.read_text(encoding="utf-8")
        lns = txt.splitlines()
        blanks = sum(1 for ln in lns if not ln.strip())
        avg_len = round(len(txt) / max(1, len(lns)), 1)
        has_table = bool(re.search(r"\bTable\s+\d+", txt, re.I))
        print(f"{sid}: lines={len(lns)} chars={len(txt)} blanks={blanks} avg_line_len={avg_len} has_table_ref={has_table}")
        for idx, ln in enumerate(lns[:5], 1):
            print(f"  L{idx}: {ln[:200]}")
    print(f"=== STEP 7 ===\npool_defeitos={n_def_pool} pool_controles={n_ctl_pool}")


if __name__ == "__main__":
    main()
