"""
title: Export CIMO/Toulmin
author: Cognitia
version: 1.0.0
required_open_webui_version: 0.5.0
description: >
    Message-toolbar action that exports a Toulmin analysis to Excel and JSON by
    calling the knowledge-claims FastAPI service, then returns download links.
"""

# Runs INSIDE Open WebUI. Keep thin: the FastAPI service builds the files; this
# action only forwards the analysis text and renders base64 download links.

from __future__ import annotations

import base64
from typing import Any, Optional

import httpx
from pydantic import BaseModel, Field

_XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _content_to_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(
            p.get("text", "") if isinstance(p, dict) else str(p) for p in content if isinstance(p, (dict, str))
        )
    return ""


class Action:
    class Valves(BaseModel):
        KC_API_BASE_URL: str = Field(
            default="http://knowledge-claims:8100",
            description="Base URL of the knowledge-claims FastAPI service.",
        )
        REQUEST_TIMEOUT_S: int = Field(default=120)

    def __init__(self) -> None:
        self.valves = self.Valves()

    async def action(
        self,
        body: dict,
        __event_emitter__: Any = None,
        __user__: Optional[dict] = None,
        **_: Any,
    ) -> None:
        messages = body.get("messages", [])
        if not messages:
            return
        analysis_text = _content_to_text(messages[-1].get("content", ""))
        if not analysis_text.strip():
            if __event_emitter__:
                await __event_emitter__(
                    {"type": "message", "data": {"content": "\n\n_No analysis text found to export._"}}
                )
            return

        payload = {"analysis_text": analysis_text}
        async with httpx.AsyncClient(
            base_url=self.valves.KC_API_BASE_URL, timeout=self.valves.REQUEST_TIMEOUT_S
        ) as client:
            xlsx_resp = await client.post("/export/excel", json=payload)
            xlsx_resp.raise_for_status()
            json_resp = await client.post("/export/json", json=payload)
            json_resp.raise_for_status()

        xlsx_b64 = base64.b64encode(xlsx_resp.content).decode("ascii")
        json_b64 = base64.b64encode(json_resp.content).decode("ascii")
        # The Excel endpoint falls back to CSV if openpyxl is missing; detect via content-type.
        is_xlsx = _XLSX_MIME in xlsx_resp.headers.get("content-type", "")
        xlsx_name, xlsx_mime = (
            ("cimo_toulmin_analyse.xlsx", _XLSX_MIME) if is_xlsx else ("cimo_toulmin_analyse.csv", "text/csv")
        )

        links = (
            f"\n\n**Downloads:** "
            f"[{xlsx_name}](data:{xlsx_mime};base64,{xlsx_b64}) · "
            f"[cimo_toulmin_evidence_matrix.json](data:application/json;base64,{json_b64})"
        )
        if __event_emitter__:
            await __event_emitter__({"type": "message", "data": {"content": links}})
