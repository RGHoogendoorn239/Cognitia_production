"""FastAPI dependency providers.

``get_call_llm`` and ``get_db`` are declared as dependencies so tests can override
them (a canned LLM callable and a SQLite session) without touching the LLM gateway
or Postgres.
"""

from __future__ import annotations

from collections.abc import Iterator
from functools import lru_cache
from typing import Optional

from fastapi import Header
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.services.llm import CallLLM, build_call_llm


@lru_cache
def get_call_llm() -> CallLLM:
    return build_call_llm()


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_user_id(x_owui_user_id: Optional[str] = Header(default=None)) -> Optional[str]:
    """The Open WebUI user id, forwarded by the pipe as the ``X-OWUI-User-Id`` header."""
    return x_owui_user_id
