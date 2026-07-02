"""Phase 3 — CIMO / Toulmin analysis (Toulmin).

Analyse and qualify CIMO conjectures, assigning knowledge levels and Toulmin
structure. Accepts optional evidence documents, an optional hierarchy .xlsx, and
optional ``wisdom_context`` (RAG passages the pipe pulls from the knowledge base).
"""

from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app import repository
from app.config import settings
from app.dependencies import get_call_llm, get_db, get_user_id
from app.domain import run_cimo_toulmin_analysis
from app.schemas import TextResult
from app.services.extraction import extract_text
from app.services.llm import CallLLM

router = APIRouter(tags=["knowledge-claims"])


@router.post("/analysis", response_model=TextResult)
def analysis(
    conjectures_text: str = Form(""),
    conjectures_file: Optional[UploadFile] = File(None),
    evidence_texts: List[str] = Form(default=[]),
    evidence_files: List[UploadFile] = File(default=[]),
    hierarchy_file: Optional[UploadFile] = File(None),
    wisdom_context: str = Form(""),
    call_llm: CallLLM = Depends(get_call_llm),
    db: Session = Depends(get_db),
    user_id: Optional[str] = Depends(get_user_id),
) -> TextResult:
    # Conjectures: pasted text (from a prior phase) or an uploaded document.
    text = conjectures_text.strip()
    if not text and conjectures_file is not None:
        text = extract_text(conjectures_file.file.read(), conjectures_file.filename or "")
    text = text[: settings.cap_conjectures]
    if not text.strip():
        raise HTTPException(status_code=422, detail="No CIMO conjectures provided (text or file).")

    # Evidence: pre-extracted text (forwarded by the pipe) + uploaded files.
    evidence: list[str] = [t[: settings.cap_evidence_each] for t in evidence_texts if t.strip()]
    for f in evidence_files or []:
        extracted = extract_text(f.file.read(), f.filename or "")
        if extracted.strip():
            evidence.append(extracted[: settings.cap_evidence_each])

    hierarchy_bytes = hierarchy_file.file.read() if hierarchy_file is not None else None
    wisdom = wisdom_context.strip()[: settings.cap_wisdom_context] or None

    result = run_cimo_toulmin_analysis(
        text,
        evidence or None,
        call_llm=call_llm,
        hierarchy_xlsx_bytes=hierarchy_bytes,
        wisdom_context=wisdom,
    )
    run = repository.save_run(
        db,
        phase="analysis",
        input_text=text,
        output_text=result,
        owui_user_id=user_id,
        meta={
            "model": settings.llm_model,
            "n_evidence": len(evidence),
            "used_hierarchy_file": hierarchy_bytes is not None,
            "used_wisdom_context": wisdom is not None,
        },
    )
    return TextResult(result=result, run_id=run.id)
