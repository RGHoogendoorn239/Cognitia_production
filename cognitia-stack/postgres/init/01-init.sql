-- Runs once, on an empty data directory, connected to POSTGRES_DB (the Open WebUI
-- database). For an EXISTING volume, run these statements manually instead.

-- pgvector for Open WebUI's document vectors (VECTOR_DB=pgvector).
CREATE EXTENSION IF NOT EXISTS vector;

-- Raise IVFFlat approximate-search recall. pgvector defaults to ivfflat.probes = 1,
-- which only scans 1 of the index's lists and misses true nearest neighbours — RAG
-- then retrieves irrelevant chunks. Probe more lists for good recall (still fast at
-- this corpus size). Applied at the database level so all Open WebUI connections use it.
DO $$ BEGIN
  EXECUTE format('ALTER DATABASE %I SET ivfflat.probes = 20', current_database());
END $$;

-- Separate database for the knowledge-claims service, isolated from Open WebUI's
-- tables. Alembic (in the service container) creates the schema inside it.
SELECT 'CREATE DATABASE cognitia_kc'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'cognitia_kc')\gexec
