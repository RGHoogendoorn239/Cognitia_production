#!/usr/bin/env python3
"""Smoke-test the HR DataLab LLM gateway used by the Cognitia stack.

Runs one chat completion and one embeddings call against the OpenAI-compatible
gateway and asserts the embedding is 1024-dimensional. Zero dependencies (stdlib
only) so it can be run from anywhere on the NetBird mesh:

    DATALAB_API_KEY=sk-... python scripts/smoke_test.py

Env (all optional except the key; defaults match .env.example):
    DATALAB_BASE_URL   default http://100.104.254.98:4000/v1
    DATALAB_API_KEY    required
    LLM_MODEL          default qwen3.6-35b
    EMBEDDING_MODEL    default qwen3-embed-0.6b
    LLM_MAX_TOKENS     default 8000
    EMBEDDING_DIM      default 1024   (asserted)

Exit code 0 = both calls passed; 1 = a failure (details on stderr).
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

BASE_URL = os.environ.get("DATALAB_BASE_URL", "http://100.104.254.98:4000/v1").rstrip("/")
API_KEY = os.environ.get("DATALAB_API_KEY", "").strip()
LLM_MODEL = os.environ.get("LLM_MODEL", "qwen3.6-35b")
EMBEDDING_MODEL = os.environ.get("EMBEDDING_MODEL", "qwen3-embed-0.6b")
MAX_TOKENS = int(os.environ.get("LLM_MAX_TOKENS", "8000"))
EXPECTED_DIM = int(os.environ.get("EMBEDDING_DIM", "1024"))

TIMEOUT_S = 120


def _post(path: str, payload: dict) -> dict:
    url = f"{BASE_URL}{path}"
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {API_KEY}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        raise SystemExit(f"FAIL {path}: HTTP {exc.code} {exc.reason}\n{body}") from exc
    except urllib.error.URLError as exc:
        raise SystemExit(
            f"FAIL {path}: cannot reach {url} ({exc.reason}). "
            "Is the host on the NetBird mesh and DATALAB_BASE_URL correct?"
        ) from exc


def test_chat() -> None:
    print(f"[chat] POST {BASE_URL}/chat/completions  model={LLM_MODEL} max_tokens={MAX_TOKENS}")
    resp = _post(
        "/chat/completions",
        {
            "model": LLM_MODEL,
            "messages": [{"role": "user", "content": "Reply with exactly: pong"}],
            "max_tokens": MAX_TOKENS,
            "temperature": 0.0,
        },
    )
    choices = resp.get("choices") or []
    if not choices:
        raise SystemExit(f"FAIL chat: no choices in response: {json.dumps(resp)[:500]}")
    message = choices[0].get("message", {}) or {}
    content = (message.get("content") or "").strip()
    finish = choices[0].get("finish_reason")
    if not content:
        # Reasoning model may have spent the whole budget thinking.
        reasoning = (message.get("reasoning_content") or "").strip()
        detail = "(has reasoning_content)" if reasoning else "(no reasoning_content either)"
        raise SystemExit(
            f"FAIL chat: empty visible content, finish_reason={finish} {detail}. "
            "Raise LLM_MAX_TOKENS if this is the reasoning model."
        )
    print(f"[chat] OK — finish_reason={finish}, content: {content[:80]!r}")


def test_embeddings() -> None:
    print(f"[embed] POST {BASE_URL}/embeddings  model={EMBEDDING_MODEL}")
    resp = _post(
        "/embeddings",
        {"model": EMBEDDING_MODEL, "input": "Cognitia embedding smoke test."},
    )
    data = resp.get("data") or []
    if not data:
        raise SystemExit(f"FAIL embed: no data in response: {json.dumps(resp)[:500]}")
    vector = data[0].get("embedding") or []
    dim = len(vector)
    if dim != EXPECTED_DIM:
        raise SystemExit(f"FAIL embed: expected dim {EXPECTED_DIM}, got {dim}")
    print(f"[embed] OK — embedding length == {dim}")


def main() -> None:
    if not API_KEY:
        raise SystemExit("FAIL: DATALAB_API_KEY is not set.")
    test_chat()
    test_embeddings()
    print("\nSMOKE TEST PASSED ✅  (chat completion + 1024-dim embedding)")


if __name__ == "__main__":
    main()
