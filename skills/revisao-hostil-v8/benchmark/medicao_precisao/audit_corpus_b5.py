#!/usr/bin/env python3
"""Auditoria objetiva do corpus B5 (61 entradas: 30 defeitos + 31 controles)."""
from __future__ import annotations

import concurrent.futures
import hashlib
import html
import json
import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
BENCH_DIR = ROOT.parent
TEXTOS_DIR = ROOT / "textos"
TEXTOS_DIR.mkdir(parents=True, exist_ok=True)

HEADERS = {
    "User-Agent": "RevisaoHostilBenchmarkAudit/0.4 (mailto:audit@example.org)",
    "Accept": "application/json, application/xml, text/html;q=0.9, */*;q=0.8",
}

DEFECTS: list[dict[str, Any]] = [
    {"id": "D01", "doi": "10.1186/s40101-025-00418-2", "journal": "Journal of Physiological Anthropology", "pub_date": "2026-03-09", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC13045034/", "errata_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC13640286/", "elem_type": "tabela", "image_only": False, "target_hint": "Table 4"},
    {"id": "D02", "doi": "10.1016/j.jcmgh.2025.101634", "journal": "Cellular and Molecular Gastroenterology and Hepatology", "pub_date": "2026", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC12662119/", "errata_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC13059310/", "elem_type": "figura", "image_only": True, "target_hint": "Figure 8"},
    {"id": "D03", "doi": "10.3390/vaccines14020188", "journal": "Vaccines (Basel)", "pub_date": "2026-02-18", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC12945240/", "errata_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC13211746/", "elem_type": "tabela", "image_only": False, "target_hint": "Table 2"},
    {"id": "D04", "doi": "10.1523/JNEUROSCI.2204-25.2026", "journal": "Journal of Neuroscience", "pub_date": "2026-04-15", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC13078597/", "errata_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC13393531/", "elem_type": "figura", "image_only": True, "target_hint": "Figure 2"},
    {"id": "D05", "doi": "10.1002/jex2.70107", "journal": "Journal of Extracellular Biology", "pub_date": "2026-02-22", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC12927977/", "errata_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC13132340/", "elem_type": "figura", "image_only": True, "target_hint": "Figure 4"},
    {"id": "D06", "doi": "10.1038/s44321-026-00444-2", "journal": "EMBO Molecular Medicine", "pub_date": "2026-05-21", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC13365489/", "errata_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC13658792/", "elem_type": "figura", "image_only": True, "target_hint": "Figure 5"},
    {"id": "D07", "doi": "10.1186/s12917-026-05686-3", "journal": "BMC Veterinary Research", "pub_date": "2026-07-07", "url": "https://doi.org/10.1186/s12917-026-05686-3", "errata_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC13749638/", "elem_type": "tabela", "image_only": False, "target_hint": "Table 1"},
    {"id": "D08", "doi": "10.1186/s12872-026-05757-1", "journal": "BMC Cardiovascular Disorders", "pub_date": "2026-03-25", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC13137587/", "errata_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC13227761/", "elem_type": "tabela", "image_only": False, "target_hint": "Table 1"},
    {"id": "D09", "doi": "10.1186/s41747-026-00722-1", "journal": "European Radiology Experimental", "pub_date": "2026-05-07", "url": "https://doi.org/10.1186/s41747-026-00722-1", "errata_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC13272740/", "elem_type": "figura", "image_only": True, "target_hint": "Figure 2"},
    {"id": "D10", "doi": "10.1186/s12917-026-05304-2", "journal": "BMC Veterinary Research", "pub_date": "2026", "url": "https://doi.org/10.1186/s12917-026-05304-2", "errata_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC13330264/", "elem_type": "texto", "image_only": False, "target_hint": "vatinoxan"},
    {"id": "D11", "doi": "10.3389/fpsyt.2026.1798572", "journal": "Frontiers in Psychiatry", "pub_date": "2026-06-30", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC13369129/", "errata_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC13417785/", "elem_type": "tabela", "image_only": False, "target_hint": "Table 2"},
    {"id": "D12", "doi": "10.1038/s41746-026-02915-9", "journal": "npj Digital Medicine", "pub_date": "2026-07-06", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC13356027/", "errata_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC13661591/", "elem_type": "tabela", "image_only": False, "target_hint": "Table 1"},
    {"id": "D13", "doi": "10.1016/j.bioactmat.2026.02.031", "journal": "Bioactive Materials", "pub_date": "2026-03-26", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC13059125/", "errata_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC13085003/", "elem_type": "figura", "image_only": True, "target_hint": "Figure 7"},
    {"id": "D14", "doi": "10.1007/s12105-026-01893-4", "journal": "Head and Neck Pathology", "pub_date": "2026-02-24", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC12932794/", "errata_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC13241564/", "elem_type": "tabela", "image_only": False, "target_hint": "Table 1"},
    {"id": "D15", "doi": "10.1038/s41467-026-71810-4", "journal": "Nature Communications", "pub_date": "2026-04-17", "url": "https://www.nature.com/articles/s41467-026-71810-4", "errata_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC13710949/", "elem_type": "figura", "image_only": True, "target_hint": "Fig. 6"},
    {"id": "D16", "doi": "10.1038/s41598-026-43941-7", "journal": "Scientific Reports", "pub_date": "2026-03-11", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC13100069/", "errata_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC13558606/", "elem_type": "figura", "image_only": True, "target_hint": "Figure 4"},
    {"id": "D17", "doi": "10.3390/cancers18091478", "journal": "Cancers (Basel)", "pub_date": "2026-05-04", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC13162712/", "errata_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC13359960/", "elem_type": "tabela", "image_only": False, "target_hint": "Table 2"},
    {"id": "D18", "doi": "10.3390/cancers18020181", "journal": "Cancers (Basel)", "pub_date": "2026-01-06", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC12838868/", "errata_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC13255801/", "elem_type": "tabela", "image_only": False, "target_hint": "Table 2"},
    {"id": "D19", "doi": "10.1371/journal.pone.0341704", "journal": "PLOS ONE", "pub_date": "2026-06-02", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC13229344/", "errata_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC13489411/", "elem_type": "figura", "image_only": True, "target_hint": "Fig 10"},
    {"id": "D20", "doi": "10.1371/journal.pone.0351868", "journal": "PLOS ONE", "pub_date": "2026-06-18", "url": "https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0351868", "errata_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC13722168/", "elem_type": "tabela", "image_only": False, "target_hint": "Table 3"},
    {"id": "D21", "doi": "10.1038/s41598-026-58992-z", "journal": "Scientific Reports", "pub_date": "2026-06-29", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC13315010/", "errata_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC13342512/", "elem_type": "equação", "image_only": False, "target_hint": "11"},
    {"id": "D22", "doi": "10.3390/en19194520", "journal": "Energies", "pub_date": "2026-09-23", "url": "https://www.mdpi.com/1996-1073/19/19/4520", "errata_url": "https://www.mdpi.com/1996-1073/19/23/5748", "elem_type": "texto", "image_only": False, "target_hint": "18,760"},
    {"id": "D23", "doi": "10.3390/en19071770", "journal": "Energies", "pub_date": "2026-04-03", "url": "https://www.mdpi.com/1996-1073/19/7/1770", "errata_url": "https://www.mdpi.com/1996-1073/19/14/3293", "elem_type": "figura", "image_only": True, "target_hint": "Figure 26"},
    {"id": "D24", "doi": "10.3390/nano16020090", "journal": "Nanomaterials", "pub_date": "2026-01-09", "url": "https://www.mdpi.com/2079-4991/16/2/90", "errata_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC13764811/", "elem_type": "tabela", "image_only": False, "target_hint": "Table 4"},
    {"id": "D25", "doi": "10.3390/s26196229", "journal": "Sensors", "pub_date": "2026-09-30", "url": "https://www.mdpi.com/1424-8220/26/19/6229", "errata_url": "https://www.mdpi.com/1424-8220/26/23/7468", "elem_type": "tabela", "image_only": False, "target_hint": "Table 1"},
    {"id": "D26", "doi": "10.3390/electronics15040756", "journal": "Electronics", "pub_date": "2026", "url": "https://www.mdpi.com/2079-9292/15/4/756", "errata_url": "https://www.mdpi.com/2079-9292/15/9/1769", "elem_type": "equação", "image_only": False, "target_hint": "Equation (1)"},
    {"id": "D27", "doi": "10.1038/s41377-025-02115-2", "journal": "Light: Science & Applications", "pub_date": "2026-01-03", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC12764778/", "errata_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC13087046/", "elem_type": "figura", "image_only": True, "target_hint": "Fig. 2"},
    {"id": "D28", "doi": "10.3390/ma19153243", "journal": "Materials", "pub_date": "2026-07-31", "url": "https://www.mdpi.com/1996-1944/19/15/3243", "errata_url": "https://www.mdpi.com/1996-1944/19/23/5042", "elem_type": "tabela", "image_only": False, "target_hint": "Table 6"},
    {"id": "D29", "doi": "10.3390/math14020349", "journal": "Mathematics", "pub_date": "2026-01-20", "url": "https://www.mdpi.com/2227-7390/14/2/349", "errata_url": "https://www.mdpi.com/2227-7390/14/19/3550", "elem_type": "equação", "image_only": False, "target_hint": "A1"},
    {"id": "D30", "doi": "10.3389/frobt.2026.1816301", "journal": "Frontiers in Robotics and AI", "pub_date": "2026-05-13", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC13213176/", "errata_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC13358329/", "elem_type": "figura", "image_only": True, "target_hint": "Figure 6"},
]

CONTROLS: list[dict[str, Any]] = [
    {"id": "C01", "doi": "10.1038/s41598-024-55658-6", "journal": "Scientific Reports", "pub_date": "2024-02-28", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC10902391/"},
    {"id": "C02", "doi": "10.1186/s12967-023-04827-8", "journal": "Journal of Translational Medicine", "pub_date": "2024-01-04", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC10765856/"},
    {"id": "C03", "doi": "10.1136/bmjopen-2023-081789", "journal": "BMJ Open", "pub_date": "2024-05-23", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC11328631/"},
    {"id": "C04", "doi": "10.7717/peerj.17756", "journal": "PeerJ", "pub_date": "2024-08-06", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC11313415/"},
    {"id": "C05", "doi": "10.1038/s41598-024-64935-3", "journal": "Scientific Reports", "pub_date": "2024-07-04", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC11224319/"},
    {"id": "C06", "doi": "10.1371/journal.pone.0309969", "journal": "PLOS ONE", "pub_date": "2024-10-23", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC11498668/"},
    {"id": "C07", "doi": "10.1136/bmjopen-2023-080718", "journal": "BMJ Open", "pub_date": "2024-09-16", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC11409280/"},
    {"id": "C08", "doi": "10.1371/journal.pbio.3002645", "journal": "PLOS Biology", "pub_date": "2024-08-22", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC11340897/"},
    {"id": "C09", "doi": "10.2471/BLT.24.292168", "journal": "Bulletin of the World Health Organization", "pub_date": "2024-12-11", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC11774214/"},
    {"id": "C10", "doi": "10.1186/s12889-024-20842-w", "journal": "BMC Public Health", "pub_date": "2024-12-18", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC11656966/"},
    {"id": "C11", "doi": "10.1186/s12916-024-03406-y", "journal": "BMC Medicine", "pub_date": "2024-05-07", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC11077757/"},
    {"id": "C12", "doi": "10.1186/s12916-024-03328-9", "journal": "BMC Medicine", "pub_date": "2024-03-19", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC10949764/"},
    {"id": "C13", "doi": "10.1038/s41467-024-52308-3", "journal": "Nature Communications", "pub_date": "2024-09-13", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC11399433/"},
    {"id": "C14", "doi": "10.1186/s12885-024-12333-3", "journal": "BMC Cancer", "pub_date": "2024-05-13", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC11089690/"},
    {"id": "C15", "doi": "10.1186/s12864-024-10295-1", "journal": "BMC Genomics", "pub_date": "2024-04-25", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC11046907/"},
    {"id": "C16", "doi": "10.1371/journal.ppat.1012171", "journal": "PLOS Pathogens", "pub_date": "2024-04-29", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC11081500/"},
    {"id": "C17", "doi": "10.1371/journal.ppat.1012709", "journal": "PLOS Pathogens", "pub_date": "2024-11-19", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC11614238/"},
    {"id": "C18", "doi": "10.1371/journal.pgen.1011356", "journal": "PLOS Genetics", "pub_date": "2024-08-07", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC11333000/"},
    {"id": "C19", "doi": "10.1186/s12859-024-05759-w", "journal": "BMC Bioinformatics", "pub_date": "2024-03-29", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC11265146/"},
    {"id": "C20", "doi": "10.1186/s13059-024-03410-8", "journal": "Genome Biology", "pub_date": "2024-10-14", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC11472465/"},
    {"id": "C21", "doi": "10.1186/s40168-024-01939-1", "journal": "Microbiome", "pub_date": "2024-11-01", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC11529176/"},
    {"id": "C22", "doi": "10.3390/nano15010034", "journal": "Nanomaterials", "pub_date": "2024-12-29", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC11722174/"},
    {"id": "C23", "doi": "10.3390/s24030740", "journal": "Sensors", "pub_date": "2024-01-23", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC10857366/"},
    {"id": "C24", "doi": "10.3390/s24144463", "journal": "Sensors", "pub_date": "2024-07-10", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC11281215/"},
    {"id": "C25", "doi": "10.3390/en17122887", "journal": "Energies", "pub_date": "2024-06-12", "url": "https://www.mdpi.com/1996-1073/17/12/2887"},
    {"id": "C26", "doi": "10.3390/en17133242", "journal": "Energies", "pub_date": "2024-07-01", "url": "https://www.mdpi.com/1996-1073/17/13/3242"},
    {"id": "C27", "doi": "10.3390/electronics13193837", "journal": "Electronics", "pub_date": "2024-09-28", "url": "https://www.mdpi.com/2079-9292/13/19/3837"},
    {"id": "C28", "doi": "10.3390/electronics13132489", "journal": "Electronics", "pub_date": "2024-06-25", "url": "https://www.mdpi.com/2079-9292/13/13/2489"},
    {"id": "C29", "doi": "10.3390/math12131924", "journal": "Mathematics", "pub_date": "2024-06-21", "url": "https://www.mdpi.com/2227-7390/12/13/1924"},
    {"id": "C30", "doi": "10.3390/math12172612", "journal": "Mathematics", "pub_date": "2024-08-23", "url": "https://www.mdpi.com/2227-7390/12/17/2612"},
    {"id": "C31", "doi": "10.3390/ma17133138", "journal": "Materials", "pub_date": "2024-06-27", "url": "https://www.mdpi.com/1996-1944/17/13/3138", "reserva": True},
]


def http_get(url: str, timeout: int = 20) -> tuple[int, str]:
    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = resp.read()
            return resp.status, data.decode("utf-8", errors="replace")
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


def html_to_text(html_str: str) -> str:
    cleaned = re.sub(r"(?is)<(script|style|nav|header|footer)[^>]*>.*?</\1>", " ", html_str)
    cleaned = re.sub(r"(?i)</(p|div|tr|li|h[1-6]|section|br)\b[^>]*>", "\n", cleaned)
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    cleaned = html.unescape(cleaned)
    lines = [" ".join(ln.split()) for ln in cleaned.splitlines()]
    return "\n".join(ln for ln in lines if ln)


def extract_pmcid(url: str) -> str | None:
    m = re.search(r"(PMC\d+)", url, re.IGNORECASE)
    return m.group(1).upper() if m else None


def load_r3_r6_dois() -> set[str]:
    dois: set[str] = set()
    for p in BENCH_DIR.glob("PREREGISTRO*.md"):
        txt = p.read_text(encoding="utf-8", errors="replace")
        for m in re.findall(r"10\.\d{4,9}/[^\s\]\)\"'`,;]+", txt):
            dois.add(m.lower().rstrip("."))
    for fname in ("cases.json", "manifest.json"):
        fp = BENCH_DIR / fname
        if fp.is_file():
            txt = fp.read_text(encoding="utf-8", errors="replace")
            for m in re.findall(r"10\.\d{4,9}/[^\s\]\)\"'`,;]+", txt):
                dois.add(m.lower().rstrip("."))
    return dois


def count_element_lines(text: str, hint: str, elem_type: str) -> int | None:
    if not text:
        return None
    lines = text.splitlines()
    pat = re.compile(re.escape(hint), re.IGNORECASE)
    for idx, ln in enumerate(lines):
        if pat.search(ln):
            if elem_type == "tabela":
                # count contiguous table/caption block up to next section heading or 80 lines
                cnt = 1
                for j in range(idx + 1, min(len(lines), idx + 80)):
                    if re.match(r"^(Table\s+\d+|Figure\s+\d+|Fig\.\s*\d+|Discussion|Conclusions|Methods|Results|References)\b", lines[j], re.I):
                        break
                    cnt += 1
                    if len(lines[j]) > 250 and cnt > 3:
                        break
                return cnt
            return 1
    return None


def audit_one(entry: dict[str, Any], is_defect: bool, r3_r6_dois: set[str]) -> dict[str, Any]:
    doi = entry["doi"]
    res: dict[str, Any] = {
        "id": entry["id"],
        "grupo": "defeito" if is_defect else "controle",
        "conjunto": "reserva" if entry.get("reserva") else "a_sortear",
        "doi": doi,
        "journal_listed": entry["journal"],
        "pub_date_listed": entry["pub_date"],
        "in_r3_r6": doi.lower() in r3_r6_dois,
    }
    # 1. Crossref
    cr_code, cr_body = http_get(f"https://api.crossref.org/works/{urllib.parse.quote(doi, safe='')}")
    res["crossref_http"] = cr_code
    cr_updates = []
    if cr_code == 200:
        try:
            msg = json.loads(cr_body)["message"]
            res["cr_journal"] = (msg.get("container-title") or [""])[0]
            dp = msg.get("published", {}).get("date-parts", [[None]])[0]
            res["cr_year"] = dp[0] if dp else None
            rel = msg.get("relation") or {}
            if rel:
                for rk, rv in rel.items():
                    if any(w in rk.lower() for w in ("update", "correct", "retract", "errat")):
                        cr_updates.append(rk)
            if msg.get("updated-by"):
                cr_updates.append("updated-by")
        except Exception as e:
            res["cr_error"] = str(e)
    res["cr_updates"] = cr_updates

    # 2. Europe PMC search by DOI
    epmc_url = f"https://www.ebi.ac.uk/europepmc/webservices/rest/search?query=DOI:%22{urllib.parse.quote(doi)}%22&format=json&resultType=core"
    ep_code, ep_body = http_get(epmc_url)
    pmcid = extract_pmcid(entry["url"])
    ep_corr = []
    if ep_code == 200:
        try:
            hits = json.loads(ep_body).get("resultList", {}).get("result", [])
            if hits:
                h0 = hits[0]
                if not pmcid and h0.get("pmcid"):
                    pmcid = h0["pmcid"]
                cc = (h0.get("commentCorrectionList") or {}).get("commentCorrection", [])
                for c in cc:
                    ctype = str(c.get("type", ""))
                    if any(w in ctype.lower() for w in ("errat", "correct", "retract")):
                        ep_corr.append(ctype)
        except Exception:
            pass
    res["pmcid"] = pmcid
    res["epmc_corrections"] = ep_corr

    # 3. Errata check for defects
    if is_defect:
        res["elem_type"] = entry["elem_type"]
        res["image_only"] = entry["image_only"]
        err_pmc = extract_pmcid(entry["errata_url"])
        if err_pmc:
            ec, _ = http_get(f"https://www.ebi.ac.uk/europepmc/webservices/rest/{err_pmc}/fullTextXML")
            res["errata_http"] = ec
        else:
            ec, _ = http_get(entry["errata_url"])
            res["errata_http"] = ec
    else:
        if cr_code == 200:
            if cr_updates or ep_corr:
                res["errata_check"] = f"ALERTA: cr={cr_updates}, epmc={ep_corr}"
            else:
                res["errata_check"] = "sem_errata_crossref_epmc"
        else:
            res["errata_check"] = "nao_verificado"

    # 4. Extract full text
    text = ""
    text_source = "none"
    if pmcid:
        xc, xbody = http_get(f"https://www.ebi.ac.uk/europepmc/webservices/rest/{pmcid}/fullTextXML")
        if xc == 200 and "<article" in xbody:
            text = xml_to_text(xbody)
            text_source = f"epmc_xml:{pmcid}"
    if not text:
        hc, hbody = http_get(entry["url"])
        res["url_http"] = hc
        if hc == 200 and len(hbody) > 500:
            text = html_to_text(hbody)
            text_source = f"html:{hc}"

    res["text_source"] = text_source
    if text and len(text) > 200:
        out_path = TEXTOS_DIR / f"{entry['id']}.txt"
        out_path.write_text(text, encoding="utf-8")
        res["txt_lines"] = len(text.splitlines())
        res["txt_sha256"] = hashlib.sha256(out_path.read_bytes()).hexdigest()
        if is_defect:
            res["elem_lines"] = count_element_lines(text, entry["target_hint"], entry["elem_type"])
    else:
        res["txt_lines"] = 0
        res["txt_sha256"] = None
        if is_defect:
            res["elem_lines"] = None

    return res


def main() -> None:
    r3_r6_dois = load_r3_r6_dois()
    all_items = [(d, True) for d in DEFECTS] + [(c, False) for c in CONTROLS]
    results: list[dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        futs = [ex.submit(audit_one, item, is_def, r3_r6_dois) for item, is_def in all_items]
        for f in futs:
            results.append(f.result())

    results.sort(key=lambda r: (0 if r["grupo"] == "defeito" else 1, r["id"]))
    out_json = ROOT / "auditoria_b5.json"
    out_json.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")

    # Print concise summary
    n_def_ok = sum(1 for r in results if r["grupo"] == "defeito" and r["crossref_http"] == 200 and r["txt_sha256"])
    n_ctl_ok = sum(1 for r in results if r["grupo"] == "controle" and r["crossref_http"] == 200 and r["txt_sha256"])
    n_r36 = sum(1 for r in results if r["in_r3_r6"])
    j_def = Counter(r["journal_listed"] for r in results if r["grupo"] == "defeito")
    j_ctl = Counter(r["journal_listed"] for r in results if r["grupo"] == "controle" and r["conjunto"] != "reserva")
    print(f"Total audited: {len(results)} | Defects CR+TXT ok: {n_def_ok}/30 | Controls CR+TXT ok: {n_ctl_ok}/31 | In R3-R6: {n_r36}")
    print(f"Max journal count defects: {max(j_def.values())} | controls (30): {max(j_ctl.values())}")
    for r in results:
        if r["crossref_http"] != 200 or not r["txt_sha256"] or r.get("cr_updates") and r["grupo"] == "controle" or r.get("epmc_corrections") and r["grupo"] == "controle":
            print("ISSUE:", r["id"], r["doi"], "cr=", r["crossref_http"], "src=", r["text_source"], "err=", r.get("errata_http"), "chk=", r.get("errata_check"))


if __name__ == "__main__":
    main()
