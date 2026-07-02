#!/bin/sh
# Apply migrations, then start the API. Migrations are idempotent (alembic tracks
# applied revisions), so this is safe on every container start.
set -e

echo "[knowledge-claims] Running database migrations (alembic upgrade head)..."
alembic upgrade head

echo "[knowledge-claims] Starting API on :8100..."
exec uvicorn app.main:app --host 0.0.0.0 --port 8100
