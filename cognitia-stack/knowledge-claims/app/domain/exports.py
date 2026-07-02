"""Parsing of Toulmin LLM output and Excel/JSON export builders.

Lifted verbatim from the original ``backend/knowledge_claims_service.py``.
Uses openpyxl when available, otherwise falls back to CSV.
"""

from __future__ import annotations

import io
import json
import re
from typing import List, Optional

# Excel-export: gebruik openpyxl indien beschikbaar, anders CSV
try:
    import openpyxl
    from openpyxl.styles import Font

    HAS_OPENPYXL = True
except ImportError:
    HAS_OPENPYXL = False


# Mapping van mogelijke LLM-headers naar Excel-kolomnamen (zoals in technische specificatie)
_TOULMIN_HEADER_MAP = {
    "claim": "CLAIM",
    "data": "DATA",
    "warrant": "WARRANT",
    "backing": "BACKING",
    "rebuttal": "REBUTTAL",
    "qualifier": "QUALIFIER",
    "context (c)": "CONTEXT_C",
    "context": "CONTEXT_C",
    "interventie (i)": "INTERVENTIE_I",
    "interventie": "INTERVENTIE_I",
    "mechanisme (m)": "MECHANISME_M",
    "mechanisme": "MECHANISME_M",
    "outcome (o)": "OUTCOME_O",
    "outcome": "OUTCOME_O",
    "gevon indicatoren": "INDICATOR_VECTOR",  # typo-variant
    "gevonden indicatoren": "INDICATOR_VECTOR",
    "verwijzingen naar procedures": "PROCEDURE_VECTOR",
    "level_nummer": "LEVEL_NUMBER",
    "level nummer": "LEVEL_NUMBER",
    "level_label": "LEVEL_LABEL",
    "level label": "LEVEL_LABEL",
    "zekerheidsniveau": "CERTAINTY_SCORE",
    "explicietheid": "EXPLICIETHEID_SCORE",
    "kennisniveau": "LEVEL",
    "onderbouwing": "EVIDENCE_MATRIX",
    "cimo-analyse": "CIMO_ANALYSE",
}
# Volgorde kolommen in Excel (technische specificatie)
_TOULMIN_EXCEL_COLUMNS = [
    "CLAIM",
    "DATA",
    "WARRANT",
    "BACKING",
    "REBUTTAL",
    "QUALIFIER",
    "LEVEL",
    "INDICATOR_VECTOR",
    "PROCEDURE_VECTOR",
    "CERTAINTY_SCORE",
    "EXPLICIETHEID_SCORE",
    "LEVEL_NUMBER",
    "LEVEL_LABEL",
    "EVIDENCE_MATRIX",
    "CONTEXT_C",
    "INTERVENTIE_I",
    "MECHANISME_M",
    "OUTCOME_O",
    "CIMO_ANALYSE",
]


def _normalize_header(s: str) -> Optional[str]:
    """Herkent een regel als header en geeft de genormaliseerde Excel-kolomnaam terug."""
    s = s.strip()
    # Alleen regels die met **, -, of een bekend label gevolgd door : beginnen
    if not (
        s.startswith(("*", "-"))
        or re.match(
            r"^(claim|data|warrant|backing|rebuttal|qualifier|level[_ ]?(nummer|label)?|"
            r"gevonden indicatoren|verwijzingen naar procedures|zekerheidsniveau|"
            r"explicietheid|kennisniveau|onderbouwing|context|interventie|mechanisme|outcome)\s*:",
            s,
            re.IGNORECASE,
        )
    ):
        return None
    # **Claim**: of **Claim** of - **Claim**: of Claim:
    m = re.match(r"^[-*]*\s*\*{0,2}([^*:]+)\*{0,2}\s*:?\s*(.*)$", s, re.IGNORECASE)
    if m:
        label = m.group(1).strip().lower()
        for key, col in _TOULMIN_HEADER_MAP.items():
            if key in label or label in key:
                return col
        if "claim" in label:
            return "CLAIM"
        if "data" in label:
            return "DATA"
        if "warrant" in label:
            return "WARRANT"
        if "qualifier" in label:
            return "QUALIFIER"
        if "level" in label and "nummer" in label:
            return "LEVEL_NUMBER"
        if "level" in label and "label" in label:
            return "LEVEL_LABEL"
        if "indicator" in label or "indicatoren" in label:
            return "INDICATOR_VECTOR"
        if "procedure" in label:
            return "PROCEDURE_VECTOR"
        if "zekerheid" in label:
            return "CERTAINTY_SCORE"
        if "explicietheid" in label:
            return "EXPLICIETHEID_SCORE"
        if "onderbouwing" in label:
            return "EVIDENCE_MATRIX"
        if "context" in label:
            return "CONTEXT_C"
        if "interventie" in label:
            return "INTERVENTIE_I"
        if "mechanisme" in label:
            return "MECHANISME_M"
        if "outcome" in label:
            return "OUTCOME_O"
    # Alleen "Header:" zonder sterretjes
    for key, col in _TOULMIN_HEADER_MAP.items():
        if s.lower().startswith(key + ":"):
            return col
    if re.match(r"^[a-z\s]+:\s*", s.lower()):
        pre = s.split(":", 1)[0].strip().lower()
        for k, col in _TOULMIN_HEADER_MAP.items():
            if k in pre or pre in k:
                return col
    return None


def parse_toulmin_results_for_excel(analysis_text: str) -> List[dict]:
    """
    Parset de LLM-tekst naar gestructureerde rijen voor Excel.
    Herkent headers zoals **Claim**:, **Data**:, Level_nummer:, etc. en vult alle kolommen.
    Eén rij per 'vermoeden'; bij nieuwe **Claim** start een nieuwe rij.
    """
    rows: List[dict] = []
    current: dict = {}
    last_key: Optional[str] = None
    lines = analysis_text.split("\n")

    for line in lines:
        line_stripped = line.strip()
        if not line_stripped:
            continue
        col = _normalize_header(line_stripped)
        if col is not None:
            # Nieuwe header: bij **Claim** of LEVEL_NUMBER e.d. een nieuwe rij starten als we al een Claim hebben
            if col == "CLAIM" and current and current.get("CLAIM"):
                rows.append(current)
                current = {}
            # Waarde: tekst na de eerste dubbele punt
            if ":" in line_stripped:
                value = line_stripped.split(":", 1)[-1].strip().strip("-* ")
            else:
                value = ""
            current[col] = value
            last_key = col
            continue
        # Geen header: voortzetting van vorige veld
        if last_key and current is not None:
            current[last_key] = (current.get(last_key) or "") + "\n" + line_stripped

    if current:
        rows.append(current)

    if not rows:
        rows = [{"CLAIM": analysis_text[:32000]}]

    # Zorg dat elke rij alle kolommen heeft (leeg waar niet gevuld)
    out = []
    for r in rows:
        row = {}
        for c in _TOULMIN_EXCEL_COLUMNS:
            row[c] = r.get(c, "")
        for k, v in r.items():
            if k not in row:
                row[k] = v
        out.append(row)
    return out


def _clean_excel_text(val: str) -> str:
    """
    Remove characters that are illegal in Excel's XML representation.
    This avoids openpyxl IllegalCharacterError when writing LLM output.
    """
    if not isinstance(val, str):
        return val
    # Excel (XML 1.0) does not allow control chars except tab, LF, CR.
    # Replace disallowed control characters with a space.
    return "".join(ch if ch in ("\t", "\n", "\r") or ord(ch) >= 32 else " " for ch in val)


def build_toulmin_excel(analysis_text: str) -> bytes:
    """
    Maakt een Excel-bestand van de Toulmin/CIMO-analyse.
    Gebruikt openpyxl indien beschikbaar, anders een CSV in memory (als .csv string).
    """
    rows = parse_toulmin_results_for_excel(analysis_text)

    if HAS_OPENPYXL and rows:
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "CIMO-Toulmin analyse"
        header_font = Font(bold=True)
        all_keys = set()
        for r in rows:
            all_keys.update(r.keys())
        # Vaste kolomvolgorde (technische specificatie); daarna eventuele extra keys
        headers = list(_TOULMIN_EXCEL_COLUMNS)
        for k in sorted(all_keys):
            if k not in headers:
                headers.append(k)
        for col, h in enumerate(headers, 1):
            ws.cell(row=1, column=col, value=h)
            ws.cell(row=1, column=col).font = header_font
        for row_idx, row in enumerate(rows, 2):
            for col_idx, h in enumerate(headers, 1):
                val = row.get(h, "")
                if isinstance(val, str):
                    # Truncate very long strings for Excel cell limit
                    if len(val) > 32767:
                        val = val[:32700] + "..."
                    # Strip illegal XML characters
                    val = _clean_excel_text(val)
                ws.cell(row=row_idx, column=col_idx, value=val)
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        return buf.getvalue()

    # Geen openpyxl of lege rijen: CSV
    import csv

    sbuf = io.StringIO()
    if rows:
        all_keys_list = list(rows[0].keys())
        writer = csv.DictWriter(sbuf, fieldnames=all_keys_list)
        writer.writeheader()
        writer.writerows(rows)
    else:
        sbuf.write("Analyse\n")
        sbuf.write(analysis_text.replace("\n", " "))
    return sbuf.getvalue().encode("utf-8-sig")


def get_excel_extension() -> str:
    return ".xlsx" if HAS_OPENPYXL else ".csv"


def build_toulmin_json(analysis_text: str) -> str:
    """
    Exporteert de Toulmin-analyse als JSON (technische specificatie: evidence_matrix / results).
    Bevat per claim: claim, data, warrant, qualifier, level_number, level_label,
    zekerheidsniveau, explicietheid, gevonden indicatoren, procedures.
    """
    rows = parse_toulmin_results_for_excel(analysis_text)
    # Normaliseer keys voor JSON (behoud alle velden)
    out: dict = {
        "source": "GDGO_Toulmin_Weaver",
        "hierarchy_reference": "2025 11 13 kennisclaims_hierarchie",
        "claims": [],
    }
    for i, row in enumerate(rows):
        claim_entry = {"index": i + 1}
        for k, v in row.items():
            if v and isinstance(v, str) and len(v) > 5000:
                v = v[:5000] + "..."
            claim_entry[k] = v
        out["claims"].append(claim_entry)
    return json.dumps(out, ensure_ascii=False, indent=2)
