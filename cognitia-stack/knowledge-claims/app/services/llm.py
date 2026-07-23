"""OpenAI-compatible gateway client and the injected ``call_llm`` callable.

The service talks to the HR DataLab shared LLM gateway (LiteLLM), which speaks the
OpenAI API (``/v1/chat/completions``) — NOT Ollama's ``/api/*``. The old Ollama
client (``ollama_request`` / ``/api/chat``) has been replaced with the ``openai``
SDK pointed at ``settings.datalab_base_url`` with ``settings.datalab_api_key``.

``call_llm(messages, temperature=...)`` keeps the same signature the domain layer
expects, so orchestration/tests are unchanged.

The chat model (``qwen3.6-35b``) is a REASONING model: it emits its thinking trace
in ``reasoning_content`` and the answer in ``content``. Without a generous
``max_tokens`` it can spend the whole budget thinking and return empty visible
content, so ``settings.llm_max_tokens`` (>= 8000) is always sent.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, List

from openai import OpenAI, OpenAIError

from app.config import settings

# A chat message is a plain ``{"role": ..., "content": ...}`` dict.
Message = Dict[str, str]
CallLLM = Callable[..., str]


def _make_client() -> OpenAI:
    return OpenAI(
        base_url=settings.datalab_base_url,
        api_key=settings.datalab_api_key or "missing-key",
        timeout=settings.llm_timeout_s,
    )


def build_call_llm() -> CallLLM:
    """Return a ``call_llm(messages, temperature=...)`` callable bound to the gateway.

    Synchronous by design — the domain layer is synchronous and FastAPI runs sync
    route handlers in a threadpool, so no async is needed here.
    """
    client = _make_client()

    def call_llm(messages: List[Message], temperature: float = 0.4) -> str:
        try:
            resp = client.chat.completions.create(
                model=settings.llm_model,
                messages=messages,  # type: ignore[arg-type]
                temperature=temperature,
                max_tokens=settings.llm_max_tokens,
            )  # non-streaming (default) — we need the full message at once
        except OpenAIError as exc:
            raise RuntimeError(f"LLM gateway request failed: {exc}") from exc

        if not resp.choices:
            raise RuntimeError("LLM gateway returned no choices.")

        message = resp.choices[0].message
        content = (message.content or "").strip()
        if content:
            return content

        # Reasoning model produced only a thinking trace (usually because it hit the
        # token ceiling). Fall back to the trace so the caller isn't handed an empty
        # string, and surface a clear hint to raise LLM_MAX_TOKENS.
        reasoning = getattr(message, "reasoning_content", None)
        if not reasoning and message.model_extra:
            reasoning = message.model_extra.get("reasoning_content")
        finish_reason = resp.choices[0].finish_reason
        if reasoning:
            return str(reasoning).strip()
        raise RuntimeError(
            "LLM gateway returned empty content "
            f"(finish_reason={finish_reason}). If this is the reasoning model, "
            "raise LLM_MAX_TOKENS."
        )

    return call_llm


def check_model_connections() -> Dict[str, Any]:
    """Check gateway reachability and whether the LLM + embedding models are listed.

    Uses the OpenAI-compatible ``GET /v1/models`` endpoint (the gateway equivalent
    of Ollama's ``/api/tags``).
    """
    try:
        client = _make_client()
        models = client.models.list()
        available = {m.id for m in models.data}
    except OpenAIError as exc:
        return {
            "gateway_reachable": False,
            "llm_available": False,
            "embedding_available": False,
            "detail": f"Could not reach LLM gateway at {settings.datalab_base_url}: {exc}",
        }

    return {
        "gateway_reachable": True,
        "llm_available": settings.llm_model in available,
        "embedding_available": settings.embedding_model in available,
        "detail": "ok",
    }
