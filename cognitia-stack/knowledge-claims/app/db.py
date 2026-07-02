"""SQLAlchemy engine, session factory and declarative base.

A synchronous engine is used deliberately: the domain layer is synchronous and
FastAPI runs sync route handlers in a threadpool, so async DB access would add
complexity for no benefit. ``KC_DATABASE_URL`` points at Postgres in Docker and
at SQLite in tests.
"""

from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import settings


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


def _make_engine(url: str):
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    return create_engine(url, connect_args=connect_args, pool_pre_ping=True, future=True)


engine = _make_engine(settings.kc_database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
