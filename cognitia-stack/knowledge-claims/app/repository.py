"""Thin data-access layer for :class:`app.models.AnalysisRun`.

Keeps SQLAlchemy usage out of the routers and entirely out of the domain layer.
"""

from __future__ import annotations

from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AnalysisRun


def save_run(
    db: Session,
    *,
    phase: str,
    input_text: str,
    output_text: str,
    owui_user_id: Optional[str] = None,
    meta: Optional[dict[str, Any]] = None,
) -> AnalysisRun:
    run = AnalysisRun(
        phase=phase,
        input_text=input_text,
        output_text=output_text,
        owui_user_id=owui_user_id,
        meta=meta or {},
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def get_run(db: Session, run_id: int) -> Optional[AnalysisRun]:
    return db.get(AnalysisRun, run_id)


def list_runs(db: Session, owui_user_id: Optional[str] = None, limit: int = 50) -> list[AnalysisRun]:
    stmt = select(AnalysisRun).order_by(AnalysisRun.created_at.desc()).limit(limit)
    if owui_user_id:
        stmt = stmt.where(AnalysisRun.owui_user_id == owui_user_id)
    return list(db.scalars(stmt))
