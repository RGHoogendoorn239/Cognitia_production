"""Pydantic request/response models for the API."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str = "ok"
    gateway_reachable: bool
    llm_model: str
    llm_available: bool
    embedding_model: str
    embedding_available: bool
    has_openpyxl: bool
    detail: str = "ok"


class SemanticNetworkRequest(BaseModel):
    central_concept: str = Field(..., min_length=1)
    related_concepts: list[str] = Field(default_factory=list)


class CimoRequest(BaseModel):
    semantic_network_text: str = Field(..., min_length=1)


class TextResult(BaseModel):
    result: str
    run_id: Optional[int] = None


class ConceptsResult(BaseModel):
    central: str
    related: list[str]


class ExportRequest(BaseModel):
    """Export accepts either raw ``analysis_text`` (stateless) or a stored ``run_id``."""

    analysis_text: Optional[str] = None
    run_id: Optional[int] = None


class RunSummary(BaseModel):
    id: int
    phase: str
    owui_user_id: Optional[str] = None
    input_preview: str
    output_preview: str
    created_at: datetime


class RunDetail(BaseModel):
    id: int
    phase: str
    owui_user_id: Optional[str] = None
    input_text: str
    output_text: str
    meta: dict
    created_at: datetime
