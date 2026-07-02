"""Ollama client and the injected ``call_llm`` callable.

Ported from the original ``backend/core.py`` (``ollama_request`` / ``call_llm`` /
``check_model_connections``), swapping ``urllib`` for ``httpx`` and keeping the
``/api/chat`` request body identical. ``num_ctx`` is set explicitly so llama3
uses its full context window instead of the 2k default.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, List

import httpx

from app.config import settings

# A chat message is a plain ``{"role": ..., "content": ...}`` dict.
Message = Dict[str, str]
CallLLM = Callable[..., str]


def build_call_llm() -> CallLLM:
    """Return a ``call_llm(messages, temperature=...)`` callable bound to Ollama.

    The returned callable is synchronous — the domain layer is synchronous and
    FastAPI runs sync route handlers in a threadpool, so no async is needed here.
    """
    client = httpx.Client(timeout=settings.llm_timeout_s)

    def call_llm(messages: List[Message], temperature: float = 0.4) -> str:
        options: Dict[str, Any] = {"temperature": temperature}
        if settings.llm_num_ctx:
            options["num_ctx"] = settings.llm_num_ctx
        try:
            resp = client.post(
                f"{settings.ollama_base_url}/api/chat",
                json={
                    "model": settings.llm_model,
                    "messages": messages,
                    "options": options,
                    "stream": False,
                },
            )
            resp.raise_for_status()
            data = resp.json()
        except httpx.HTTPError as exc:
            raise RuntimeError(f"Ollama request failed: {exc}") from exc
        if isinstance(data, dict) and data.get("error"):
            raise RuntimeError(f"Ollama error: {data['error']}")
        return (data.get("message", {}) or {}).get("content", "").strip()

    return call_llm


def check_model_connections() -> Dict[str, Any]:
    """Check Ollama reachability and whether the LLM + embedding models exist.

    Mirrors the health logic from the original ``core.py.check_model_connections``.
    """
    try:
        resp = httpx.get(f"{settings.ollama_base_url}/api/tags", timeout=3.0)
        resp.raise_for_status()
        payload = resp.json()
    except (httpx.HTTPError, ValueError) as exc:
        return {
            "ollama_reachable": False,
            "llm_available": False,
            "embedding_available": False,
            "detail": f"Could not reach Ollama at {settings.ollama_base_url}: {exc}",
        }

    models = payload.get("models", []) if isinstance(payload, dict) else []
    available = {m.get("name", "").split(":")[0] for m in models if isinstance(m, dict)}
    return {
        "ollama_reachable": True,
        "llm_available": settings.llm_model in available,
        "embedding_available": settings.embedding_model in available,
        "detail": "ok",
    }
