# Cognitia Stack

A self-hosted deployment that replaces the original Cognitia Streamlit app with a
professional, multi-user stack:

- **Open WebUI** — chat, RAG over uploaded documents, user management, per-user
  document collections (Modes 1 & 2, no custom code).
- **Ollama** — local LLM (`llama3`) + embeddings (`nomic-embed-text`).
- **Postgres + pgvector** — one database for Open WebUI's app data *and* the
  document vectors.
- **knowledge-claims** — a small FastAPI service that implements the custom
  Aristoteles → Denyer → Toulmin knowledge-claims workflow (Mode 3), surfaced in
  Open WebUI through a Pipe function.

```
┌──────────────── docker compose (one network) ────────────────┐
│  ollama (host)     llama3.1 + nomic-embed-text  (GPU/Metal)   │
│  postgres          pgvector  ├─ openwebui   (app data + vec)  │
│                              └─ cognitia_kc (analysis runs)   │
│  open-webui        chat + RAG + auth + Knowledge  :3000       │
│                     └─ Pipe/Action ─► knowledge-claims        │
│  knowledge-claims  FastAPI  :8100  (calls ollama)             │
└───────────────────────────────────────────────────────────────┘
```

## Prerequisites

- Docker + Docker Compose.
- **Ollama running on the host** (default — GPU/Metal accelerated, much faster than in-container CPU):
  ```bash
  brew install ollama            # macOS (or https://ollama.com/download)
  brew services start ollama     # persistent daemon
  ollama pull llama3.1 && ollama pull nomic-embed-text
  ```
  The stack reaches it at `http://host.docker.internal:11434`. Want everything in
  Docker instead? See [Ollama options](#ollama-options).
- ~6 GB free disk for the two models.

## Quick start

```bash
cd cognitia-stack
cp .env.example .env   # set POSTGRES_PASSWORD, WEBUI_SECRET_KEY; optionally OWUI_ADMIN_* (see below)
docker compose up -d
```

This starts Postgres, Open WebUI, the knowledge-claims service, and a one-shot
provisioner (see [Auto-provisioning Mode 3](#auto-provisioning-mode-3)), all
pointed at the host-native Ollama.

When everything is healthy:

- Open WebUI: <http://localhost:3000>
- knowledge-claims API + docs: <http://localhost:8100/docs>

Check health:

```bash
docker compose ps
curl -s localhost:8100/health | python -m json.tool
```

## The three modes

| Mode | Where | Setup |
|------|-------|-------|
| **1. Chat (RAG)** | Open WebUI chat | Create a Knowledge collection, upload docs, chat against it. |
| **2. Document review** | Open WebUI model preset | Import `openwebui/models/reviewer_model.json` — see [docs/MODE2_REVIEWER_MODEL.md](docs/MODE2_REVIEWER_MODEL.md). |
| **3. Knowledge claims** | `knowledge-claims` service + Pipe | **Auto-installed** by the provisioner (or one-time admin import) — see [docs/PIPE_INSTALL.md](docs/PIPE_INSTALL.md). |

## Users & documents

Handled entirely by Open WebUI — see [docs/ADMIN_SETUP.md](docs/ADMIN_SETUP.md).
The **first** account to register becomes the admin; everyone else lands as
`pending` and must be approved by the admin. Each user manages their own
document collections under **Workspace → Knowledge** (private, group, or public).

The corpus starts **empty** — users upload their own documents.

## Auto-provisioning Mode 3

The `owui-provisioner` one-shot service installs and enables the two Mode-3
functions (`kc_pipe`, `kc_export_action`) via the Open WebUI API, so a fresh
deploy has the four **KC:** models and the export button ready — **no manual
paste, and it's a one-time global install, not per-user.**

To enable it on a fresh deployment, set in `.env` before `docker compose up -d`:

```bash
OWUI_ADMIN_NAME=Admin
OWUI_ADMIN_EMAIL=admin@yourorg.com
OWUI_ADMIN_PASSWORD=a-strong-password
```

The provisioner creates that admin (first user) and installs the functions. It is
idempotent and **skips gracefully** (exit 0) if no creds are set or an admin
already exists with other credentials — so it never blocks `up`. To (re)provision
an existing instance whose admin you don't have the password for, pass a
pre-minted `OWUI_TOKEN` instead. Manual import remains available as a fallback
(see [docs/PIPE_INSTALL.md](docs/PIPE_INSTALL.md)).

## Ollama options

**Host-native (default, recommended).** Fastest — uses the host GPU/Metal. Keep
`OLLAMA_BASE_URL=http://host.docker.internal:11434` in `.env` and run Ollama on
the host (see [Prerequisites](#prerequisites)).

**Bundled container.** Runs Ollama inside Docker (CPU on macOS — slower). Enable:

```bash
# in .env:  OLLAMA_BASE_URL=http://ollama:11434
docker compose --profile bundled-ollama up -d
```

For an NVIDIA GPU with the bundled container, add the GPU override and the
Container Toolkit on the host:

```bash
docker compose --profile bundled-ollama -f docker-compose.yml -f docker-compose.gpu.yml up -d
```

## Developing the knowledge-claims service

```bash
cd knowledge-claims
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt

# From the stack root, the quality gate:
cd ..
ruff check . && ruff format --check . && mypy knowledge-claims/app && pytest
```

Or install the pre-commit gate once: `pip install pre-commit && pre-commit install`.

### Database migrations

The service owns the `cognitia_kc` database. Migrations run automatically on
container start (`alembic upgrade head`). To add a migration during development:

```bash
cd knowledge-claims
KC_DATABASE_URL=sqlite:///./dev.db alembic revision --autogenerate -m "describe change"
KC_DATABASE_URL=sqlite:///./dev.db alembic upgrade head
```

## Layout

```
cognitia-stack/
├── docker-compose.yml / .gpu.yml   # the stack
├── .env.example                    # config
├── pyproject.toml / .pre-commit-config.yaml   # code-quality tooling
├── ollama/entrypoint.sh            # model bootstrap
├── postgres/init/01-init.sql       # pgvector + cognitia_kc DB
├── openwebui/
│   ├── functions/                  # kc_pipe.py, kc_export_action.py (import into OWUI)
│   └── models/reviewer_model.json  # Mode-2 preset
├── knowledge-claims/               # FastAPI service (app/, alembic/, tests/)
└── docs/                           # admin + install guides
```

## Relationship to the original app

The original Streamlit app (repo root) is left untouched as a reference. Its
validated knowledge-claims logic and academic prompts were lifted verbatim into
`knowledge-claims/app/domain/` (guarded by a prompt-snapshot test). Its RAG code
is intentionally dropped — Open WebUI provides RAG.
