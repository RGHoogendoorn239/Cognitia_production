"""Health endpoint: LLM gateway reachability + model availability + openpyxl presence."""

from __future__ import annotations

from fastapi import APIRouter

from app.config import settings
from app.domain.exports import HAS_OPENPYXL
from app.schemas import HealthResponse
from app.services.llm import check_model_connections

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    conn = check_model_connections()
    return HealthResponse(
        status="ok" if conn["gateway_reachable"] else "degraded",
        gateway_reachable=conn["gateway_reachable"],
        llm_model=settings.llm_model,
        llm_available=conn["llm_available"],
        embedding_model=settings.embedding_model,
        embedding_available=conn["embedding_available"],
        has_openpyxl=HAS_OPENPYXL,
        detail=conn["detail"],
    )
