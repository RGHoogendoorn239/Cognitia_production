"""Run history: list a user's persisted phase executions and fetch one by id."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app import repository
from app.dependencies import get_db, get_user_id
from app.schemas import RunDetail, RunSummary

router = APIRouter(tags=["runs"])


@router.get("/runs", response_model=list[RunSummary])
def list_runs(
    db: Session = Depends(get_db),
    user_id: Optional[str] = Depends(get_user_id),
    limit: int = Query(default=50, ge=1, le=500),
) -> list[RunSummary]:
    runs = repository.list_runs(db, owui_user_id=user_id, limit=limit)
    return [
        RunSummary(
            id=r.id,
            phase=r.phase,
            owui_user_id=r.owui_user_id,
            input_preview=r.input_text[:200],
            output_preview=r.output_text[:200],
            created_at=r.created_at,
        )
        for r in runs
    ]


@router.get("/runs/{run_id}", response_model=RunDetail)
def get_run(run_id: int, db: Session = Depends(get_db)) -> RunDetail:
    run = repository.get_run(db, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail=f"run {run_id} not found")
    return RunDetail(
        id=run.id,
        phase=run.phase,
        owui_user_id=run.owui_user_id,
        input_text=run.input_text,
        output_text=run.output_text,
        meta=run.meta,
        created_at=run.created_at,
    )
