"""Export a Toulmin analysis to Excel (.xlsx/.csv) or JSON.

Accepts either raw ``analysis_text`` (stateless) or a stored ``run_id`` — the
Open WebUI export action prefers ``run_id`` when available.
"""

from __future__ import annotations

import io

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app import repository
from app.dependencies import get_db
from app.domain import build_toulmin_excel, build_toulmin_json, get_excel_extension
from app.schemas import ExportRequest

router = APIRouter(prefix="/export", tags=["export"])

_XLSX_MEDIA = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _resolve_text(req: ExportRequest, db: Session) -> str:
    if req.run_id is not None:
        run = repository.get_run(db, req.run_id)
        if run is None:
            raise HTTPException(status_code=404, detail=f"run {req.run_id} not found")
        return run.output_text
    if req.analysis_text and req.analysis_text.strip():
        return req.analysis_text
    raise HTTPException(status_code=422, detail="Provide analysis_text or run_id.")


@router.post("/excel")
def export_excel(req: ExportRequest, db: Session = Depends(get_db)) -> StreamingResponse:
    text = _resolve_text(req, db)
    data = build_toulmin_excel(text)
    ext = get_excel_extension()
    media = _XLSX_MEDIA if ext == ".xlsx" else "text/csv"
    return StreamingResponse(
        io.BytesIO(data),
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="cimo_toulmin_analyse{ext}"'},
    )


@router.post("/json")
def export_json(req: ExportRequest, db: Session = Depends(get_db)) -> StreamingResponse:
    text = _resolve_text(req, db)
    payload = build_toulmin_json(text).encode("utf-8")
    return StreamingResponse(
        io.BytesIO(payload),
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="cimo_toulmin_evidence_matrix.json"'},
    )
