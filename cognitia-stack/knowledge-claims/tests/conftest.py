"""Test fixtures.

Points the service at an isolated SQLite DB (before importing the app) and
overrides the LLM dependency with a canned, prompt-aware fake so no LLM gateway or
Postgres is needed.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

# Isolate the DB BEFORE importing anything from app (settings read env at import).
_TMPDIR = tempfile.mkdtemp(prefix="kc-test-")
os.environ["KC_DATABASE_URL"] = f"sqlite:///{_TMPDIR}/kc_test.db"

import pytest  # noqa: E402
from app import models  # noqa: E402,F401  (register tables on Base.metadata)
from app.db import Base, engine  # noqa: E402
from app.dependencies import get_call_llm  # noqa: E402
from app.main import app  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures"
SAMPLE_TOULMIN = (FIXTURES / "toulmin_sample.txt").read_text(encoding="utf-8")


def _fake_llm(messages, temperature: float = 0.4) -> str:
    """Prompt-aware canned LLM: concept-extraction gets the CENTRAL/RELATED format,
    everything else gets a realistic multi-conjecture Toulmin sample."""
    system = messages[0]["content"] if messages else ""
    if "extract one central concept" in system:
        return "CENTRAL: Sustainable business\nRELATED: circular economy, CSR, supply chain"
    return SAMPLE_TOULMIN


@pytest.fixture(autouse=True)
def _fresh_db():
    Base.metadata.create_all(engine)
    yield
    Base.metadata.drop_all(engine)


@pytest.fixture
def client():
    app.dependency_overrides[get_call_llm] = lambda: _fake_llm
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
