"""
title: Cognitia Knowledge Claims
author: Cognitia
version: 2.0.0
required_open_webui_version: 0.5.0
description: >
    A single "Cognitia Knowledge Claims" model (Aristoteles -> Denyer -> Toulmin).
    By default it runs the full pipeline. Start your message with a phase keyword
    to run just one step (and chain them, inspecting between): network: / cimo: /
    toulmin:. Thin adapter — all heavy work runs in the knowledge-claims FastAPI
    service. Not tied to any knowledge base; attach your own docs per chat.
"""

# Runs INSIDE Open WebUI. May only import what ships in the image (httpx, pydantic).

from __future__ import annotations

from typing import Any, Optional

import httpx
from pydantic import BaseModel, Field

# Message-prefix -> phase. Lets one model expose all three agents (like the
# original app's radio) plus a default full-pipeline run.
_KEYWORDS = {
    "network:": "semantic_network",
    "aristoteles:": "semantic_network",
    "semantic network:": "semantic_network",
    "cimo:": "cimo",
    "denyer:": "cimo",
    "toulmin:": "analysis",
    "analysis:": "analysis",
    "pipeline:": "pipeline",
    "full:": "pipeline",
}

_HELP = (
    "\n\n---\n"
    "_Tip: this ran the **full pipeline**. To run one step at a time (inspect/edit "
    "between them), start your message with a keyword:_ `network:`, `cimo:`, or "
    "`toulmin:`."
)


def _content_to_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        out = []
        for part in content:
            if isinstance(part, dict) and part.get("type") == "text":
                out.append(part.get("text", ""))
            elif isinstance(part, str):
                out.append(part)
        return "\n".join(out)
    return ""


class Pipe:
    class Valves(BaseModel):
        KC_API_BASE_URL: str = Field(
            default="http://knowledge-claims:8100",
            description="Base URL of the knowledge-claims FastAPI service.",
        )
        REQUEST_TIMEOUT_S: int = Field(default=600)
        EDIT_DETECT_MIN_CHARS: int = Field(
            default=120,
            description="A newest user message at least this long is treated as edited "
            "input that overrides the previous phase's output.",
        )

    class UserValves(BaseModel):
        use_attached_docs_for_certainty: bool = Field(
            default=True,
            description="Toulmin: use any attached documents / #collections to assess the certainty level.",
        )

    def __init__(self) -> None:
        self.valves = self.Valves()

    def pipes(self) -> list[dict]:
        # ONE general agent in the dropdown.
        return [{"id": "knowledge_claims", "name": "Cognitia Knowledge Claims"}]

    # --- helpers ---------------------------------------------------------

    @staticmethod
    def _last_role(messages: list[dict], role: str) -> str:
        for m in reversed(messages):
            if m.get("role") == role:
                return _content_to_text(m.get("content", ""))
        return ""

    def _detect_phase(self, user_text: str) -> tuple[str, str]:
        """Return (phase, payload). payload is the message minus the keyword."""
        stripped = user_text.strip()
        low = stripped.lower()
        for kw, phase in _KEYWORDS.items():
            if low.startswith(kw):
                return phase, stripped[len(kw) :].strip()
        return "pipeline", stripped

    def _prior_or_payload(self, payload: str, messages: list[dict]) -> str:
        """For cimo/analysis: use the (edited) payload if substantial, else the
        previous assistant message — preserving inspect/edit-between-phases."""
        if len(payload) >= self.valves.EDIT_DETECT_MIN_CHARS:
            return payload
        return self._last_role(messages, "assistant").strip() or payload

    @staticmethod
    def _parse_concepts(text: str) -> tuple[str, list[str]]:
        central, related = "", []
        for raw in text.splitlines():
            line = raw.strip()
            low = line.lower()
            if low.startswith("central:") or low.startswith("centraal:"):
                central = line.split(":", 1)[-1].strip()
            elif low.startswith("related:") or low.startswith("verwant:"):
                related = [x.strip() for x in line.split(":", 1)[-1].split(",") if x.strip()]
        if not central:
            parts = [p.strip() for p in text.replace("\n", ",").split(",") if p.strip()]
            if parts:
                central, related = parts[0], parts[1:11]
        return central, related[:10]

    @staticmethod
    def _extract_injected_context(body: dict) -> str:
        """Any RAG context Open WebUI injected (attached #collection or dropped files)."""
        parts: list[str] = []
        for m in body.get("messages", []):
            if m.get("role") == "system":
                t = _content_to_text(m.get("content", ""))
                if any(tok in t for tok in ("<source", "<context", "Cognitia")):
                    parts.append(t)
        for f in body.get("files", []) or []:
            content = ""
            if isinstance(f, dict):
                content = f.get("content") or f.get("file", {}).get("data", {}).get("content", "")
            if content:
                parts.append(content)
        return "\n\n".join(p for p in parts if p).strip()

    @staticmethod
    def _headers(user: Optional[dict]) -> dict:
        return {"X-OWUI-User-Id": str(user["id"])} if user and user.get("id") else {}

    def _uservalves(self, user: Optional[dict]) -> "Pipe.UserValves":
        raw = (user or {}).get("valves") if user else None
        if isinstance(raw, self.UserValves):
            return raw
        if isinstance(raw, dict):
            return self.UserValves(**raw)
        return self.UserValves()

    # --- dispatch --------------------------------------------------------

    async def pipe(
        self,
        body: dict,
        __user__: Optional[dict] = None,
        __request__: Any = None,
        __event_emitter__: Any = None,
    ) -> str:
        messages = body.get("messages", [])
        user_text = self._last_role(messages, "user")
        if not user_text.strip():
            return "Send a central concept (e.g. `Central: Circular economy` / `Related: recycling, supply chain`) to run the pipeline, or start with `network:` / `cimo:` / `toulmin:` to run one step."
        phase, payload = self._detect_phase(user_text)
        uv = self._uservalves(__user__)

        async with httpx.AsyncClient(
            base_url=self.valves.KC_API_BASE_URL,
            timeout=self.valves.REQUEST_TIMEOUT_S,
            headers=self._headers(__user__),
        ) as client:
            if phase == "semantic_network":
                return await self._semantic_network(client, payload or user_text)
            if phase == "cimo":
                return await self._cimo(client, self._prior_or_payload(payload, messages))
            if phase == "analysis":
                return await self._analysis(client, self._prior_or_payload(payload, messages), body, uv)
            return await self._pipeline(client, payload, body, uv, __event_emitter__)

    async def _semantic_network(self, client: httpx.AsyncClient, text: str) -> str:
        central, related = self._parse_concepts(text)
        if not central:
            return "Please provide a central concept, e.g. `network: Central: Sustainable business / Related: circular economy, CSR`."
        r = await client.post("/semantic-network", json={"central_concept": central, "related_concepts": related})
        r.raise_for_status()
        return r.json()["result"]

    async def _cimo(self, client: httpx.AsyncClient, network: str) -> str:
        if not network.strip():
            return "No semantic network found. Run the `network:` step first, or paste a network after `cimo:`."
        r = await client.post("/cimo-structuring", json={"semantic_network_text": network})
        r.raise_for_status()
        return r.json()["result"]

    async def _analysis(self, client: httpx.AsyncClient, conjectures: str, body: dict, uv: "Pipe.UserValves") -> str:
        if not conjectures.strip():
            return "No CIMO conjectures found. Run the `cimo:` step first, or paste conjectures after `toulmin:`."
        data = {"conjectures_text": conjectures}
        if uv.use_attached_docs_for_certainty:
            wisdom = self._extract_injected_context(body)
            if wisdom:
                data["wisdom_context"] = wisdom
        r = await client.post("/analysis", data=data)
        r.raise_for_status()
        return r.json()["result"] + "\n\n---\n_Use the **Export CIMO/Toulmin** action to download Excel/JSON._"

    async def _pipeline(
        self, client: httpx.AsyncClient, payload: str, body: dict, uv: "Pipe.UserValves", event_emitter: Any
    ) -> str:
        async def _status(msg: str, done: bool = False) -> None:
            if event_emitter:
                await event_emitter({"type": "status", "data": {"description": msg, "done": done}})

        central, related = self._parse_concepts(payload)
        if not central:
            return "Please provide a central concept to run the pipeline (e.g. `Central: Circular economy` / `Related: recycling, supply chain`)."

        await _status("Phase 1/3 — semantic network (Aristoteles)…")
        r1 = await client.post("/semantic-network", json={"central_concept": central, "related_concepts": related})
        r1.raise_for_status()
        network = r1.json()["result"]

        await _status("Phase 2/3 — CIMO conjectures (Denyer)…")
        r2 = await client.post("/cimo-structuring", json={"semantic_network_text": network})
        r2.raise_for_status()
        cimo = r2.json()["result"]

        await _status("Phase 3/3 — Toulmin analysis…")
        data = {"conjectures_text": cimo}
        if uv.use_attached_docs_for_certainty:
            wisdom = self._extract_injected_context(body)
            if wisdom:
                data["wisdom_context"] = wisdom
        r3 = await client.post("/analysis", data=data)
        r3.raise_for_status()
        analysis = r3.json()["result"]
        await _status("Done", done=True)

        return (
            "## 1. Semantic network (Aristoteles)\n\n"
            f"{network}\n\n## 2. CIMO conjectures (Denyer)\n\n"
            f"{cimo}\n\n## 3. Toulmin analysis\n\n{analysis}\n\n"
            "---\n_Use the **Export CIMO/Toulmin** action to download Excel/JSON._" + _HELP
        )
