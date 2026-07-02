"""Knowledge-claims hierarchy (the 10 levels) and xlsx loader.

Lifted verbatim from the original ``backend/knowledge_claims_service.py`` so the
academic content is preserved byte-for-byte. Do not edit the prompt/hierarchy
strings without updating the snapshot test in ``tests/test_prompts_snapshot.py``.
"""

from __future__ import annotations

import io

# --- Kennisclaims-hierarchie (2025 11 13 kennisclaims_hierarchie) ---
# Exacte 10 niveaus uit PDF/Excel; als xlsx wordt meegegeven wordt die gebruikt, anders deze definitie.

HIERARCHY_LEVELS = [
    # 1. Common sense
    {
        "nummer": 1,
        "niveau": "Common sense",
        "zekerheid": "Very low",
        "explicietheid": "Implicit",
        "omschrijving": "Everyday intuitive knowledge, often unfounded",
        "indicatoren": "Spontaneous statements, experiential sayings, no explicit justification",
        "procedure": "Observation of language use and absence of testing",
    },
    # 2. Assumption
    {
        "nummer": 2,
        "niveau": "Assumption",
        "zekerheid": "Low",
        "explicietheid": "Implicit",
        "omschrijving": "Taken-for-granted starting point without evidence",
        "indicatoren": "Unquestioned assumptions, often tacit",
        "procedure": "Analysis of reasoning and detection of unsupported assumptions",
    },
    # 3. Idea
    {
        "nummer": 3,
        "niveau": "Idea",
        "zekerheid": "Low",
        "explicietheid": "Exploratory / semi-explicit",
        "omschrijving": "First thought or concept, not yet tested",
        "indicatoren": "Creative formulation, suggestive wording, open formulation",
        "procedure": "Identification of exploratory statements without empirical testing",
    },
    # 4. Hypothesis
    {
        "nummer": 4,
        "niveau": "Hypothesis",
        "zekerheid": "Medium",
        "explicietheid": "Explicit",
        "omschrijving": "Testable assumption based on observation",
        "indicatoren": 'Formulated as "if… then…", based on observation or literature',
        "procedure": "Scientific testing via experiment, survey or simulation",
    },
    # 5. Conjecture (practice-based)
    {
        "nummer": 5,
        "niveau": "Conjecture (practice-based)",
        "zekerheid": "Medium",
        "explicietheid": "Contextually explicit",
        "omschrijving": "Practice-oriented hypothesis based on experience",
        "indicatoren": '"If… then…" statements in context, often in CIMO form',
        "procedure": "Reflection on practice experience, triangulation with observation and feedback",
    },
    # 6. Experiential knowledge
    {
        "nummer": 6,
        "niveau": "Experiential knowledge",
        "zekerheid": "Fair",
        "explicietheid": "Implicit",
        "omschrijving": "Knowledge from repeated application in practice",
        "indicatoren": "Repetition of actions, implicit routines, narrative descriptions",
        "procedure": "Analysis of practice stories, observation of behaviour patterns",
    },
    # 7. Application knowledge
    {
        "nummer": 7,
        "niveau": "Application knowledge",
        "zekerheid": "High in context",
        "explicietheid": "Practice-oriented explicit",
        "omschrijving": "Knowledge that proves effective in concrete situations",
        "indicatoren": "Successful application, repeatability in context, user feedback",
        "procedure": "Evaluation of interventions in context, validation via practice results",
    },
    # 8. Expertise
    {
        "nummer": 8,
        "niveau": "Expertise",
        "zekerheid": "High",
        "explicietheid": "Domain-specific explicit",
        "omschrijving": "Validated knowledge of experts within a domain",
        "indicatoren": "Recognition by peers, publications, certification, consistent application",
        "procedure": "Peer review, portfolio analysis, domain-specific assessment",
    },
    # 9. Scientific knowledge
    {
        "nummer": 9,
        "niveau": "Scientific knowledge",
        "zekerheid": "Very high",
        "explicietheid": "Generally explicit",
        "omschrijving": "Systematically tested and replicated knowledge",
        "indicatoren": "Publications, replications, statistical validity, theoretical justification",
        "procedure": "Empirical research, systematic review, meta-analysis",
    },
    # 10. Theory
    {
        "nummer": 10,
        "niveau": "Theory",
        "zekerheid": "Highest",
        "explicietheid": "Fully explicit",
        "omschrijving": "Validated explanatory model with broad applicability",
        "indicatoren": "Conceptual models, explanatory power, cross-domain application",
        "procedure": "Theoretical testing, model validation, application in diverse contexts",
    },
]

# Text version for the system prompt (table as in PDF/Excel)
HIERARCHY_LEVELS_AND_INDICATORS = """
## Hierarchy of knowledge levels (2025 11 13 kennisclaims_hierarchie)

Use **only** the table below to determine the knowledge level. For each conjecture: (1) search in the documents and in the Cognitia passages for **indicators** and **procedure references** that match a level; (2) choose the **number (1–10)** and **level** that fit best; (3) also report **explicitness** and **certainty level** as in the table.

| Number | Level | Description | Indicators | Procedure | Certainty level | Explicitness |
|--------|-------|-------------|------------|-----------|-----------------|--------------|
| 1 | Common sense | Everyday intuitive knowledge, often unfounded | Spontaneous statements, experiential sayings, no explicit justification | Observation of language use and absence of testing | Very low | Implicit |
| 2 | Assumption | Taken-for-granted starting point without evidence | Unquestioned assumptions, often tacit | Analysis of reasoning and detection of unsupported assumptions | Low | Implicit |
| 3 | Idea | First thought or concept, not yet tested | Creative formulation, suggestive wording, open formulation | Identification of exploratory statements without empirical testing | Low | Exploratory / semi-explicit |
| 4 | Hypothesis | Testable assumption based on observation | Formulated as \"if… then…\", based on observation or literature | Scientific testing via experiment, survey or simulation | Medium | Explicit |
| 5 | Conjecture (practice-based) | Practice-oriented hypothesis based on experience | Contextualised \"if… then…\" statements, often in CIMO form | Reflection on practice experience, triangulation with observation and feedback | Medium | Contextually explicit |
| 6 | Experiential knowledge | Knowledge from repeated application in practice | Repetition of actions, implicit routines, narrative descriptions | Analysis of practice stories, observation of behaviour patterns | Fair | Implicit |
| 7 | Application knowledge | Knowledge that proves effective in concrete situations | Successful application, repeatability in context, user feedback | Evaluation of interventions in context, validation via practice results | High in context | Practice-oriented explicit |
| 8 | Expertise | Validated knowledge of experts within a domain | Recognition by peers, publications, certification, consistent application | Peer review, portfolio analysis, domain-specific assessment | High | Domain-specific explicit |
| 9 | Scientific knowledge | Systematically tested and replicated knowledge | Publications, replications, statistical validity, theoretical justification | Empirical research, systematic review, meta-analysis | Very high | Generally explicit |
| 10 | Theory | Validated explanatory model with broad applicability | Conceptual models, explanatory power, cross-domain application | Theoretical testing, model validation, application in diverse contexts | Highest | Fully explicit |
"""


def load_hierarchy_from_xlsx(path_or_bytes: str | bytes) -> str:
    """
    Leest de kennisclaims-hierarchie uit een xlsx-bestand (bijv. kennisclaims_hierarchie.xlsx).
    Geeft een tekstbeschrijving terug die in de Toulmin-systeemprompt kan worden geïnjecteerd.
    """
    try:
        import openpyxl
    except ImportError:
        return ""
    if isinstance(path_or_bytes, bytes):
        wb = openpyxl.load_workbook(io.BytesIO(path_or_bytes), read_only=True, data_only=True)
    else:
        wb = openpyxl.load_workbook(path_or_bytes, read_only=True, data_only=True)
    parts = []
    for sheet in wb.worksheets:
        parts.append(f"### Blad: {sheet.title}")
        for row in sheet.iter_rows(values_only=True):
            row_vals = [str(c) if c is not None else "" for c in row]
            if any(row_vals):
                parts.append("\t".join(row_vals))
        parts.append("")
    wb.close()
    return "\n".join(parts).strip()
