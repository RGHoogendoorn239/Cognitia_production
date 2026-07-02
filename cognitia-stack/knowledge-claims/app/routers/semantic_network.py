"""Phase 1 — Semantic network (Aristoteles).

Build a semantic network from explicit concepts, or from an uploaded document by
first extracting the central + related concepts.
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app import repository
from app.config import settings
from app.dependencies import get_call_llm, get_db, get_user_id
from app.domain import extract_concepts_from_document, run_semantic_network_builder
from app.schemas import SemanticNetworkRequest, TextResult
from app.services.extraction import extract_text
from app.services.llm import CallLLM

router = APIRouter(tags=["knowledge-claims"])


@router.post("/semantic-network", response_model=TextResult)
def semantic_network(
    req: SemanticNetworkRequest,
    call_llm: CallLLM = Depends(get_call_llm),
    db: Session = Depends(get_db),
    user_id: Optional[str] = Depends(get_user_id),
) -> TextResult:
    related = req.related_concepts[:10]
    result = run_semantic_network_builder(req.central_concept, related, call_llm=call_llm)
    run = repository.save_run(
        db,
        phase="semantic_network",
        input_text=f"CENTRAL: {req.central_concept}\nRELATED: {', '.join(related)}",
        output_text=result,
        owui_user_id=user_id,
        meta={"model": settings.llm_model, "source": "manual"},
    )
    return TextResult(result=result, run_id=run.id)


@router.post("/semantic-network/from-document", response_model=TextResult)
def semantic_network_from_document(
    file: UploadFile = File(...),
    call_llm: CallLLM = Depends(get_call_llm),
    db: Session = Depends(get_db),
    user_id: Optional[str] = Depends(get_user_id),
) -> TextResult:
    text = extract_text(file.file.read(), file.filename or "")
    if not text.strip():
        raise HTTPException(status_code=422, detail="No text extracted from the document.")

    central, related = extract_concepts_from_document(text, call_llm=call_llm)
    if not central and not related:
        raise HTTPException(status_code=422, detail="No concepts could be extracted from the document.")
    if not central and related:
        central = related[0]
        related = related[1:10]

    result = run_semantic_network_builder(central or "Main concept", related, call_llm=call_llm)
    run = repository.save_run(
        db,
        phase="semantic_network",
        input_text=f"CENTRAL: {central}\nRELATED: {', '.join(related)}",
        output_text=result,
        owui_user_id=user_id,
        meta={"model": settings.llm_model, "source": "document", "filename": file.filename},
    )
    return TextResult(result=result, run_id=run.id)
