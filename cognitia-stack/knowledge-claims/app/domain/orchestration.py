"""The four knowledge-claims phase functions.

Pure orchestration over an injected ``call_llm`` callable — no I/O, no DB, no
web framework. Lifted from the original ``backend/knowledge_claims_service.py``;
only imports were adjusted to the new package layout.
"""

from __future__ import annotations

from typing import Callable, List, Optional, Tuple

from app.domain.hierarchy import HIERARCHY_LEVELS_AND_INDICATORS, load_hierarchy_from_xlsx
from app.domain.prompts import (
    ARISTOTELOS_SYSTEM_PROMPT,
    DENYER_CIMO_SYSTEM_PROMPT,
    EXTRACT_CONCEPTS_SYSTEM_PROMPT,
    _build_toulmin_system_prompt,
)


def run_cimo_toulmin_analysis(
    conjectures_text: str,
    evidence_texts: Optional[List[str]] = None,
    call_llm: Optional[Callable[..., str]] = None,
    hierarchy_text: Optional[str] = None,
    hierarchy_xlsx_path: Optional[str] = None,
    hierarchy_xlsx_bytes: Optional[bytes] = None,
    wisdom_context: Optional[str] = None,
) -> str:
    """
    Runs a CIMO and Toulmin analysis on a document with CIMO conjectures.
    The knowledge level is determined based on indicators and procedures in the documents,
    mapped to the supplied hierarchy (default or from xlsx).
    Optional: wisdom_context = relevant passages from the Cognitia document base (RAG),
    used to determine certainty/knowledge level based on the literature.
    """
    if call_llm is None:
        raise ValueError("call_llm is required")

    # Hiërarchie: expliciet meegegeven tekst, of uit xlsx, anders standaard
    if hierarchy_text:
        hierarchy_block: Optional[str] = hierarchy_text
    elif hierarchy_xlsx_path:
        try:
            hierarchy_block = load_hierarchy_from_xlsx(hierarchy_xlsx_path)
            if hierarchy_block:
                hierarchy_block = "## Hiërarchie uit bestand (kennisclaims_hierarchie)\n\n" + hierarchy_block
        except Exception:
            hierarchy_block = HIERARCHY_LEVELS_AND_INDICATORS
    elif hierarchy_xlsx_bytes:
        try:
            hierarchy_block = load_hierarchy_from_xlsx(hierarchy_xlsx_bytes)
            if hierarchy_block:
                hierarchy_block = "## Hiërarchie uit bestand (kennisclaims_hierarchie)\n\n" + hierarchy_block
        except Exception:
            hierarchy_block = HIERARCHY_LEVELS_AND_INDICATORS
    else:
        hierarchy_block = None

    system_prompt = _build_toulmin_system_prompt(hierarchy_block)

    evidence_block = ""
    if evidence_texts:
        evidence_block = "\n\n--- Document(en) met data/bewijs ---\n\n" + "\n\n--- Volgend document ---\n\n".join(
            evidence_texts
        )

    wisdom_block = ""
    if wisdom_context and wisdom_context.strip():
        wisdom_block = """

---
## Relevant knowledge from the Cognitia document base (literature)
Use the passages below to assess whether the conjectures are supported or validated in the literature, and to underpin the certainty/knowledge level.

"""
        wisdom_block += wisdom_context.strip()

    user_content = f"""Document with CIMO conjectures:

{conjectures_text}
{evidence_block}{wisdom_block}"""

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_content},
    ]
    return call_llm(messages, temperature=0.3)


def run_cimo_structuring(
    semantic_network_text: str,
    call_llm: Optional[Callable[..., str]] = None,
) -> str:
    """Structureert een semantisch netwerk volgens CIMO-logica (Denyer)."""
    if call_llm is None:
        raise ValueError("call_llm is required")

    messages = [
        {"role": "system", "content": DENYER_CIMO_SYSTEM_PROMPT},
        {
            "role": "user",
            "content": f"""Hier is het semantisch netwerk dat geanalyseerd moet worden:

{semantic_network_text}

Analyseer dit netwerk volgens de CIMO-procedure en geef de conceptuele CIMO-rijen, vermoedens en tabellen.""",
        },
    ]
    return call_llm(messages, temperature=0.3)


def run_semantic_network_builder(
    central_concept: str,
    related_concepts: List[str],
    call_llm: Optional[Callable[..., str]] = None,
) -> str:
    """Bouwt een semantisch netwerk rond een centraal concept (Aristotelos)."""
    if call_llm is None:
        raise ValueError("call_llm is required")

    related_str = ", ".join(related_concepts) if related_concepts else "(geen specifieke concepten gegeven)"
    user_content = f"""CENTRAAL CONCEPT: {central_concept}

Verwante concepten (max 10): {related_str}

Vervaardig het semantisch netwerk volgens de zeven stappen."""

    messages = [
        {"role": "system", "content": ARISTOTELOS_SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ]
    return call_llm(messages, temperature=0.3)


def extract_concepts_from_document(
    doc_text: str,
    call_llm: Optional[Callable[..., str]] = None,
) -> Tuple[str, List[str]]:
    """Extracts central concept and related concepts (max 10) from document text via the LLM."""
    if call_llm is None:
        raise ValueError("call_llm is required")
    if not (doc_text or "").strip():
        return "", []

    # Beperk lengte voor LLM
    text = (doc_text or "").strip()[:12000]

    user_content = f"""Analyse the following document and extract the central concept and up to 10 related concepts.

Document:
{text}

Give your answer in the requested format (CENTRAL: ... and RELATED: ...)."""

    messages = [
        {"role": "system", "content": EXTRACT_CONCEPTS_SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ]
    response = call_llm(messages, temperature=0.2).strip()

    central = ""
    related: List[str] = []

    for raw_line in response.split("\n"):
        line = raw_line.strip()
        if line.upper().startswith("CENTRAL:") or line.upper().startswith("CENTRAAL:"):
            central = line.split(":", 1)[-1].strip().strip(".").strip()
        elif line.upper().startswith("RELATED:") or line.upper().startswith("VERWANT:"):
            raw = line.split(":", 1)[-1].strip()
            related = [x.strip() for x in raw.split(",") if x.strip()][:10]

    if not central and related:
        central = related[0] if related else ""
        related = related[1:10]
    return central, related
