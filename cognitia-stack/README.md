# Cognitia Stack

A self-hosted deployment that replaces the original Cognitia Streamlit app with a
professional, multi-user stack:

- **Open WebUI** — chat, RAG over uploaded documents, user management, per-user
  document collections (Modes 1 & 2, no custom code).
- **HR DataLab LLM gateway** — a shared, OpenAI-compatible **LiteLLM** endpoint that
  serves both the chat model (`qwen3.6-35b`) and the embedding model
  (`qwen3-embed-0.6b`, 1024-dim). No model runs locally in this stack.
- **litellm** — a local LiteLLM proxy that fronts the gateway. Open WebUI talks only
  to this proxy; it pools/reuses connections and retries transient failures, so bulk
  embedding (RAG indexing of many files) can't burst the shared gateway into refusing
  connections. See [The LLM gateway](#the-llm-gateway).
- **Postgres + pgvector** — one database for Open WebUI's app data *and* the
  document vectors.
- **knowledge-claims** — a small FastAPI service that implements the custom
  Aristoteles → Denyer → Toulmin knowledge-claims workflow (Mode 3), surfaced in
  Open WebUI through a Pipe function.

```
┌──────────────── docker compose (one network) ────────────────┐
│  postgres          pgvector  ├─ openwebui   (app data + vec)  │
│                              └─ cognitia_kc (analysis runs)   │
│  open-webui        chat + RAG + auth + Knowledge  :3000       │
│                     └─ Pipe/Action ─► knowledge-claims        │
│  knowledge-claims  FastAPI  :8100                             │
│  litellm           proxy :4000 (pools + retries)              │
└──────────────────────────┬────────────────────────────────────┘
              open-webui ──►│  (local, reliable)
                            ▼  OpenAI API (/v1) — over the NetBird mesh
   HR DataLab gateway (LiteLLM)  http://100.104.254.98:4000/v1
     chat: qwen3.6-35b   embeddings: qwen3-embed-0.6b (1024-dim)
```

## Documentation

| Document | What's in it |
|----------|--------------|
| **[GUIDE.md](GUIDE.md)** | **Start here.** Complete guide: bring the stack up **and** a screenshot walkthrough of using the app (upload your own docs, keep private or share, chat with citations). |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Deep technical reference — components, connections, data flows, full config reference, security, troubleshooting, reuse. |
| [docs/ADMIN_SETUP.md](docs/ADMIN_SETUP.md) | User management: first admin, approving users, groups, roles, SSO. |
| [docs/PIPE_INSTALL.md](docs/PIPE_INSTALL.md) | The 3 Cognitia agents in the dropdown and how they're installed. |
| [docs/MODE2_REVIEWER_MODEL.md](docs/MODE2_REVIEWER_MODEL.md) | Mode 2 (Document Review) preset details. |

## Prerequisites

- Docker + Docker Compose.
- **Access to the HR DataLab LLM gateway.** It is OpenAI-compatible and reachable
  only over the lab **NetBird mesh**, so the Docker host must be joined to the mesh
  and able to reach `http://100.104.254.98:4000/v1`. You need a gateway API key
  (`DATALAB_API_KEY`). No local GPU or model download is required.

Quick connectivity check from the host:

```bash
curl -s -H "Authorization: Bearer $DATALAB_API_KEY" \
  http://100.104.254.98:4000/v1/models | python -m json.tool
```

## Quick start

```bash
cd cognitia-stack
cp .env.example .env   # set POSTGRES_PASSWORD, WEBUI_SECRET_KEY, DATALAB_API_KEY;
                       # optionally OWUI_ADMIN_* (see below)
docker compose up -d
```

This starts Postgres, Open WebUI, the knowledge-claims service, and a one-shot
provisioner (see [Auto-provisioning Mode 3](#auto-provisioning-mode-3)), all
pointed at the DataLab gateway for chat and embeddings.

When everything is healthy (URLs use the ports from `.env` — defaults `3000` / `8100`,
but this deployment ships `OPEN_WEBUI_PORT=3005`):

- Open WebUI: `http://localhost:${OPEN_WEBUI_PORT}`  (e.g. <http://localhost:3005>)
- knowledge-claims API + docs: `http://localhost:${KC_PORT}/docs`  (e.g. <http://localhost:8100/docs>)

Check health:

```bash
docker compose ps
curl -s localhost:${KC_PORT:-8100}/health | python -m json.tool     # gateway_reachable: true
```

Smoke-test the gateway directly (one chat completion + one 1024-dim embedding):

```bash
DATALAB_API_KEY=... python scripts/smoke_test.py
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
deploy has the three Cognitia agents and the export button ready — **no manual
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

## The LLM gateway

Both the chat LLM and the RAG embeddings are served by the HR DataLab gateway, an
OpenAI-compatible LiteLLM endpoint. It is wired via `.env`, not code:

| Variable | Purpose |
|----------|---------|
| `DATALAB_BASE_URL` | Upstream gateway base URL (`http://100.104.254.98:4000/v1`). The local proxy points here. |
| `DATALAB_API_KEY`  | Gateway key, **and** the local proxy's master key. **Secret — never commit; lives in `.env`.** |
| `LLM_MODEL`        | Chat model (`qwen3.6-35b`). |
| `LLM_MAX_TOKENS`   | Completion budget. `qwen3.6-35b` is a **reasoning** model — keep this ≥ 8000 or visible answers can come back empty while it "thinks". |
| `EMBEDDING_MODEL`  | Embedding model (`qwen3-embed-0.6b`). |
| `EMBEDDING_DIM`    | Embedding dimension (**1024**) — sizes the pgvector column. |
| `RAG_EMBEDDING_BATCH_SIZE` | Inputs per embeddings request during indexing (default 100). |

### Why the local `litellm` proxy

Open WebUI does **not** connect to the gateway directly. Both its chat connector
(`OPENAI_API_BASE_URL`) and its RAG engine (`RAG_OPENAI_API_BASE_URL`) point at the
in-stack proxy `http://litellm:4000/v1`. The proxy holds the real gateway
credentials and forwards upstream.

This exists because bulk RAG indexing used to make Open WebUI open a fresh TCP
connection per embedding request; under that burst the **shared** gateway
intermittently refused connections (`ClientConnectorError: Connect call failed`),
silently skipping files. Routing through a proxy that **pools/reuses connections**
and **retries** (`litellm/config.yaml`: `num_retries`, `max_parallel_requests`)
makes bulk uploads reliable — Open WebUI only ever talks to the rock-solid local
proxy, and the fragile mesh connection is reused rather than churned. A 90-file
reindex that previously logged dozens of connection errors now completes with zero.

The knowledge-claims service still calls the gateway directly via the `openai` SDK
(low volume, no bursts). To point the whole stack at a different OpenAI-compatible
endpoint, change `DATALAB_BASE_URL` / `DATALAB_API_KEY` in `.env`.

### Changing the embedding model / dimension

Embedding vectors are model-specific and the pgvector column is a fixed size, so
changing the embedding model (or its dimension) means **re-embedding every
document** — there is no in-place conversion. Procedure (drop `document_chunk` + reindex):
[docs/ARCHITECTURE.md → §7](docs/ARCHITECTURE.md#7-vector-store--embeddings).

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
├── docker-compose.yml              # the stack
├── .env.example                    # config
├── pyproject.toml / .pre-commit-config.yaml   # code-quality tooling
├── postgres/init/01-init.sql       # pgvector + cognitia_kc DB (fresh volume)
├── litellm/config.yaml             # local proxy: pooling + retries to the gateway
├── scripts/smoke_test.py           # gateway chat + 1024-dim embedding check
├── openwebui/
│   ├── functions/                  # kc_pipe.py, kc_export_action.py (import into OWUI)
│   ├── models/*.json               # Mode-1/2 presets
│   └── provisioner/                # one-shot Mode-3 installer
├── knowledge-claims/               # FastAPI service (app/, alembic/, tests/)
└── docs/                           # ARCHITECTURE.md + admin/install/migration guides
```

## Relationship to the original app

The original Streamlit app (repo root) is left untouched as a reference. Its
validated knowledge-claims logic and academic prompts were lifted verbatim into
`knowledge-claims/app/domain/` (guarded by a prompt-snapshot test). Its RAG code
is intentionally dropped — Open WebUI provides RAG.
