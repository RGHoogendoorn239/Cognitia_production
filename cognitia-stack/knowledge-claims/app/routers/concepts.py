"""Concept extraction from a document (helper for the Aristoteles phase)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from app.dependencies import get_call_llm
from app.domain import extract_concepts_from_document
from app.schemas import ConceptsResult
from app.services.extraction import extract_text
from app.services.llm import CallLLM

router = APIRouter(tags=["knowledge-claims"])


@router.post("/extract-concepts", response_model=ConceptsResult)
def extract_concepts(
    file: UploadFile = File(...),
    call_llm: CallLLM = Depends(get_call_llm),
) -> ConceptsResult:
    text = extract_text(file.file.read(), file.filename or "")
    if not text.strip():
        raise HTTPException(status_code=422, detail="No text extracted from the document.")
    central, related = extract_concepts_from_document(text, call_llm=call_llm)
    return ConceptsResult(central=central, related=related)
