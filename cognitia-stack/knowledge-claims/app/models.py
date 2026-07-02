"""ORM models for the knowledge-claims service.

``AnalysisRun`` is the foundation table: every phase execution (semantic network,
CIMO structuring, Toulmin analysis, or the full pipeline) is persisted so users
get run history and exports can be regenerated from a stored ``run_id``.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class AnalysisRun(Base):
    __tablename__ = "analysis_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    # semantic_network | cimo | analysis | pipeline
    phase: Mapped[str] = mapped_column(String(32), index=True)
    # Open WebUI user id forwarded by the pipe via the X-OWUI-User-Id header.
    owui_user_id: Mapped[str | None] = mapped_column(String(128), index=True, default=None)
    input_text: Mapped[str] = mapped_column(Text, default="")
    output_text: Mapped[str] = mapped_column(Text, default="")
    # Free-form JSON: models used, applied caps, hierarchy filename, etc.
    meta: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
