"""Phase 2 — CIMO structuring (Denyer).

Turn a semantic network into CIMO conjectures. Input can be pasted text or an
uploaded document.
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app import repository
from app.config import settings
from app.dependencies import get_call_llm, get_db, get_user_id
from app.domain import run_cimo_structuring
from app.schemas import CimoRequest, TextResult
from app.services.extraction import extract_text
from app.services.llm import CallLLM

router = APIRouter(tags=["knowledge-claims"])


def _structure(
    text: str, call_llm: CallLLM, db: Session, user_id: Optional[str], source: str, filename: Optional[str]
) -> TextResult:
    trimmed = text[: settings.cap_denyer_input]
    if not trimmed.strip():
        raise HTTPException(status_code=422, detail="No semantic network text provided.")
    result = run_cimo_structuring(trimmed, call_llm=call_llm)
    run = repository.save_run(
        db,
        phase="cimo",
        input_text=trimmed,
        output_text=result,
        owui_user_id=user_id,
        meta={"model": settings.llm_model, "source": source, "filename": filename},
    )
    return TextResult(result=result, run_id=run.id)


@router.post("/cimo-structuring", response_model=TextResult)
def cimo_structuring(
    req: CimoRequest,
    call_llm: CallLLM = Depends(get_call_llm),
    db: Session = Depends(get_db),
    user_id: Optional[str] = Depends(get_user_id),
) -> TextResult:
    return _structure(req.semantic_network_text, call_llm, db, user_id, source="text", filename=None)


@router.post("/cimo-structuring/from-document", response_model=TextResult)
def cimo_structuring_from_document(
    file: UploadFile = File(...),
    call_llm: CallLLM = Depends(get_call_llm),
    db: Session = Depends(get_db),
    user_id: Optional[str] = Depends(get_user_id),
) -> TextResult:
    text = extract_text(file.file.read(), file.filename or "")
    return _structure(text, call_llm, db, user_id, source="document", filename=file.filename)
