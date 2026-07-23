"""API smoke tests with a canned LLM and an isolated SQLite DB."""

from __future__ import annotations

import io
import json
from pathlib import Path

import openpyxl
from docx import Document

SAMPLE = (Path(__file__).parent / "fixtures" / "toulmin_sample.txt").read_text(encoding="utf-8")

_DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
_XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _docx_bytes(text: str) -> bytes:
    doc = Document()
    doc.add_paragraph(text)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _hierarchy_xlsx_bytes() -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Number", "Level", "Certainty"])
    ws.append([1, "Common sense", "Very low"])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_health(client, monkeypatch):
    monkeypatch.setattr(
        "app.routers.health.check_model_connections",
        lambda: {
            "gateway_reachable": True,
            "llm_available": True,
            "embedding_available": True,
            "detail": "ok",
        },
    )
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["gateway_reachable"] is True
    assert body["llm_available"] is True


def test_semantic_network_and_history(client):
    resp = client.post(
        "/semantic-network",
        json={"central_concept": "Sustainability", "related_concepts": ["CSR", "circular economy"]},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["result"]
    assert data["run_id"]

    runs = client.get("/runs").json()
    assert any(r["phase"] == "semantic_network" for r in runs)

    detail = client.get(f"/runs/{data['run_id']}").json()
    assert detail["phase"] == "semantic_network"


def test_extract_concepts(client):
    files = {"file": ("doc.docx", _docx_bytes("A document about sustainable business and CSR."), _DOCX_MIME)}
    resp = client.post("/extract-concepts", files=files)
    assert resp.status_code == 200
    body = resp.json()
    assert body["central"] == "Sustainable business"
    assert "CSR" in body["related"]


def test_semantic_network_from_document(client):
    files = {"file": ("doc.docx", _docx_bytes("Circular economy and CSR in supply chains."), _DOCX_MIME)}
    resp = client.post("/semantic-network/from-document", files=files)
    assert resp.status_code == 200
    assert resp.json()["result"]


def test_cimo_structuring(client):
    resp = client.post("/cimo-structuring", json={"semantic_network_text": "network with concepts and relations"})
    assert resp.status_code == 200
    assert resp.json()["result"]


def test_analysis_and_export_by_run_id(client):
    resp = client.post("/analysis", data={"conjectures_text": "In X, when Y is applied, mechanism M leads to O."})
    assert resp.status_code == 200
    run_id = resp.json()["run_id"]
    assert run_id

    xlsx = client.post("/export/excel", json={"run_id": run_id})
    assert xlsx.status_code == 200
    assert "attachment" in xlsx.headers["content-disposition"]

    js = client.post("/export/json", json={"run_id": run_id})
    assert js.status_code == 200
    assert json.loads(js.content)["source"] == "GDGO_Toulmin_Weaver"


def test_analysis_with_hierarchy_and_wisdom(client):
    files = {"hierarchy_file": ("h.xlsx", _hierarchy_xlsx_bytes(), _XLSX_MIME)}
    data = {"conjectures_text": "In X, when Y, then Z.", "wisdom_context": "Relevant literature passage."}
    resp = client.post("/analysis", data=data, files=files)
    assert resp.status_code == 200
    assert resp.json()["result"]


def test_export_by_text(client):
    resp = client.post("/export/excel", json={"analysis_text": SAMPLE})
    assert resp.status_code == 200
    assert resp.content[:2] == b"PK" or b"CLAIM" in resp.content


def test_export_requires_input(client):
    resp = client.post("/export/json", json={})
    assert resp.status_code == 422
