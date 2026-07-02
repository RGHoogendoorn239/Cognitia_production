"""Export subsystem: parse round-trip and Excel/JSON builders."""

from __future__ import annotations

import json
from pathlib import Path

from app.domain import (
    build_toulmin_excel,
    build_toulmin_json,
    parse_toulmin_results_for_excel,
)
from app.domain.exports import _TOULMIN_EXCEL_COLUMNS, HAS_OPENPYXL

SAMPLE = (Path(__file__).parent / "fixtures" / "toulmin_sample.txt").read_text(encoding="utf-8")


def test_parse_produces_one_row_per_claim():
    rows = parse_toulmin_results_for_excel(SAMPLE)
    assert len(rows) == 2
    for row in rows:
        # Every column key is present (empty where not filled).
        for col in _TOULMIN_EXCEL_COLUMNS:
            assert col in row
        assert row["CLAIM"].strip()
        assert row["DATA"].strip()
        assert row["WARRANT"].strip()
        assert row["QUALIFIER"].strip()


def test_build_excel_is_valid_xlsx():
    data = build_toulmin_excel(SAMPLE)
    assert isinstance(data, bytes) and data
    if HAS_OPENPYXL:
        # xlsx files are ZIP archives.
        assert data[:4] == b"PK\x03\x04"
    else:  # CSV fallback
        assert b"CLAIM" in data


def test_build_json_round_trip():
    payload = json.loads(build_toulmin_json(SAMPLE))
    assert payload["source"] == "GDGO_Toulmin_Weaver"
    assert len(payload["claims"]) == 2
    assert payload["claims"][0]["index"] == 1


def test_empty_input_yields_single_fallback_row():
    rows = parse_toulmin_results_for_excel("just some unstructured text")
    assert len(rows) == 1
    assert rows[0]["CLAIM"]
