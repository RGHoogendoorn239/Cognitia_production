# Cognitia Stack — Architecture & Operations

A deep reference for how the stack is built, how the pieces connect, and how to run,
migrate, extend, and troubleshoot it. For a quick start see the top-level
[README](../README.md); this document is the "how it actually works" companion.

## Contents
1. [Purpose](#1-purpose)
2. [Components at a glance](#2-components-at-a-glance)
3. [Network & topology](#3-network--topology)
4. [How things connect (data flows)](#4-how-things-connect-data-flows)
5. [Configuration reference](#5-configuration-reference)
6. [The LLM gateway and the local proxy](#6-the-llm-gateway-and-the-local-proxy)
7. [Vector store & embeddings](#7-vector-store--embeddings)
8. [The three modes](#8-the-three-modes)
9. [Provisioning](#9-provisioning)
10. [Deploy & operate](#10-deploy--operate)
11. [Security notes](#11-security-notes)
12. [Development](#12-development)
13. [Troubleshooting](#13-troubleshooting)
14. [Reusing / adapting the stack](#14-reusing--adapting-the-stack)

---

## 1. Purpose

Cognitia is a multi-user, self-hosted assistant for technical business administration:
grounded RAG chat over uploaded documents, document review, and a bespoke
"knowledge-claims" analysis pipeline (Aristoteles → Denyer → Toulmin). It replaces an
earlier single-user Streamlit app (kept at the repo root as reference only).

All model inference — chat **and** embeddings — runs on the **HR DataLab shared LLM
gateway** (an OpenAI-compatible LiteLLM endpoint on the lab's NetBird mesh). Nothing
model-related runs locally; the stack is orchestration, storage, RAG, and the custom
workflow around that gateway.

## 2. Components at a glance

All services run under one `docker compose` project (`cognitia-stack`).

| Service | Image / build | Port (host→container) | Role |
|---|---|---|---|
| **postgres** | `pgvector/pgvector:pg16` | internal `5432` | Two DBs: `openwebui` (OWUI app data **+** `document_chunk` vectors) and `cognitia_kc` (KC analysis runs). |
| **litellm** | `ghcr.io/berriai/litellm:main-stable` | internal `4000` | Local proxy in front of the DataLab gateway: connection pooling + retries + concurrency cap. OWUI talks to this, not the gateway. |
| **open-webui** | `ghcr.io/open-webui/open-webui:main` | `${OPEN_WEBUI_PORT}` → `8080` | The UI: chat, RAG, auth, per-user Knowledge collections, model dropdown. |
| **knowledge-claims** | built from `knowledge-claims/` | `${KC_PORT}` → `8100` | FastAPI service implementing the Mode-3 pipeline; owns `cognitia_kc`. |
| **owui-provisioner** | built from `openwebui/provisioner/` | one-shot (no port) | Idempotently installs the 3 Cognitia agents + functions into OWUI on `up`, then exits. |

External dependency (not a container): **DataLab gateway** at `DATALAB_BASE_URL`
(default `http://100.104.254.98:4000/v1`), reachable only over the NetBird mesh.

## 3. Network & topology

Services share the default compose network and resolve each other by **service name**
(Docker DNS). Only `open-webui` and `knowledge-claims` publish host ports; `postgres`
and `litellm` are **internal-only**.

```
                          host
             ┌───────────────────────────────┐
 browser ───►│ :${OPEN_WEBUI_PORT}  open-webui│
 curl/docs ─►│ :${KC_PORT}          knowledge-claims (/docs,/health)
             └───────────────────────────────┘
   ┌───────────────── compose network: cognitia-stack_default ─────────────────┐
   │                                                                            │
   │   open-webui ──────http──► litellm ──http──► (NetBird mesh) ──► DataLab gw │
   │       │  │                    ▲                                            │
   │       │  └──http──► knowledge-claims ──http──┘ (also via the proxy)        │
   │       │                    │                                               │
   │       └──sql──► postgres ◄─┴─sql (cognitia_kc)                             │
   │                    ▲                                                       │
   │                    └── open-webui: app data + document_chunk (pgvector)    │
   │   owui-provisioner ──http──► open-webui  (one-shot, then exits)            │
   └────────────────────────────────────────────────────────────────────────────┘
```

Key point: **the only component that reaches the mesh gateway is `litellm`.** Open WebUI
*and* knowledge-claims both call the local proxy, which is the single egress point to the
shared gateway (pooling + retries for everyone).

## 4. How things connect (data flows)

### 4.1 Chat (Mode 1 / grounded chat)
1. Browser → `open-webui` `/api/chat/completions` with model `qwen3.6-35b` ("Cognitia Chat").
2. OWUI → `litellm` (`OPENAI_API_BASE_URL=http://litellm:4000/v1`) → DataLab gateway → answer.
3. If a Knowledge collection is attached (`#name`) or a file is dropped, OWUI first runs
   retrieval (§4.3) and injects the context using `RAG_TEMPLATE` (strict grounding).

### 4.2 RAG ingest (uploading / indexing documents)
1. Browser uploads a file → OWUI stores the blob (in the `openwebui` volume) and splits it
   (`CHUNK_SIZE`/`CHUNK_OVERLAP`, `RAG_TEXT_SPLITTER=character`).
2. OWUI embeds the chunks via its **OpenAI RAG engine** (`RAG_EMBEDDING_ENGINE=openai`,
   `RAG_OPENAI_API_BASE_URL=http://litellm:4000/v1`, model `qwen3-embed-0.6b`), batching
   `RAG_EMBEDDING_BATCH_SIZE` inputs per request.
3. Vectors (1024-dim) are written to the `document_chunk` table in the `openwebui` DB
   (`VECTOR_DB=pgvector`). Each file also gets a per-file collection (`file-<id>`) and, when
   added to a Knowledge base, the collection's own vectors (`<knowledge-id>`).

### 4.3 RAG query (retrieval at chat time)
1. OWUI embeds the **query** (same engine) and runs **hybrid search**
   (`ENABLE_RAG_HYBRID_SEARCH=true`: BM25 keyword + pgvector similarity) over the attached
   collection, taking `RAG_TOP_K` chunks.
2. Retrieved chunks fill `{{CONTEXT}}` in `RAG_TEMPLATE`; the model answers **only** from
   that context (or replies "I cannot assess this based on the available documents").

### 4.4 Knowledge claims (Mode 3)
1. User selects "Cognitia Knowledge Claims" (a **Pipe** function, `kc_pipe.py`, running
   inside OWUI).
2. The pipe calls `knowledge-claims` (`http://knowledge-claims:8100`) — `/semantic-network`,
   `/cimo-structuring`, `/analysis` — passing the user id via `X-OWUI-User-Id`.
3. `knowledge-claims` calls the gateway **through the `litellm` proxy** (openai SDK,
   `DATALAB_BASE_URL=http://litellm:4000/v1`) for each LLM step, persists the run to
   `cognitia_kc.analysis_runs`, and returns text.
4. The **Export** action (`kc_export_action.py`) calls `/export/excel` and `/export/json`.

### 4.5 knowledge-claims API surface
`GET /health` · `POST /semantic-network` · `POST /semantic-network/from-document` ·
`POST /extract-concepts` · `POST /cimo-structuring` · `POST /cimo-structuring/from-document` ·
`POST /analysis` · `POST /export/excel` · `POST /export/json` · `GET /runs` · `GET /runs/{id}`.
Interactive docs: `http://localhost:${KC_PORT}/docs`.

## 5. Configuration reference

All configuration is environment-driven. Secrets live in `.env` (gitignored);
`.env.example` is the committed template. Values are consumed as follows:

| Variable | Consumed by | Meaning |
|---|---|---|
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | postgres, OWUI, KC | DB credentials; `POSTGRES_DB` is the OWUI database (default `openwebui`). |
| `OPEN_WEBUI_PORT` | compose | Host port for the UI (container listens on 8080). |
| `KC_PORT` | compose | Host port for the KC API/docs (container 8100). |
| `WEBUI_SECRET_KEY` | open-webui | Session/JWT signing key. **Keep stable** or sessions/tokens invalidate. |
| `WEBUI_NAME` | open-webui | Branding shown in the UI. |
| `DATALAB_BASE_URL` | litellm (upstream) | The real gateway base URL (`…/v1`). OWUI and knowledge-claims point at the proxy (`http://litellm:4000/v1`), set in compose. |
| `DATALAB_API_KEY` | litellm (master key **and** upstream key), OWUI (proxy key), KC | The single secret. Never commit. |
| `LLM_MODEL` | provisioner presets, KC | Chat/reasoning model id (`qwen3.6-35b`). |
| `LLM_MAX_TOKENS` | provisioner presets, KC | Completion budget for the reasoning model (**≥ 8000**). |
| `EMBEDDING_MODEL` | OWUI RAG, litellm, KC health | Embedding model id (`qwen3-embed-0.6b`). |
| `EMBEDDING_DIM` | OWUI (`PGVECTOR_INITIALIZE_MAX_VECTOR_LENGTH`) | Vector column size (**1024**). Changing it requires re-embedding — see §7. |
| `RAG_EMBEDDING_BATCH_SIZE` | open-webui | Inputs per embeddings request during indexing (default 100). |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` / `RAG_TEXT_SPLITTER` | open-webui | RAG chunking (1200 / 200 / character). |
| `RAG_EMBEDDING_QUERY_PREFIX` / `RAG_EMBEDDING_CONTENT_PREFIX` | open-webui | Optional asymmetric-embedding prefixes (§7). |
| `OWUI_ADMIN_NAME` / `OWUI_ADMIN_EMAIL` / `OWUI_ADMIN_PASSWORD` / `OWUI_TOKEN` | owui-provisioner | First-admin creation / auth for auto-provisioning. |

**Fixed in `docker-compose.yml`** (not env, but worth knowing): `VECTOR_DB=pgvector`,
`ENABLE_PERSISTENT_CONFIG=false` (compose is authoritative over OWUI's DB-stored config),
`OPENAI_API_BASE_URL` / `RAG_OPENAI_API_BASE_URL = http://litellm:4000/v1`,
`RAG_TOP_K`, `ENABLE_RAG_HYBRID_SEARCH`, the strict `RAG_TEMPLATE`, `ENABLE_SIGNUP=true`,
`DEFAULT_USER_ROLE=pending`, `ENABLE_EVALUATION_ARENA_MODELS=false`.

## 6. The LLM gateway and the local proxy

### Why the proxy exists
Bulk RAG indexing made OWUI open a **fresh TCP connection per embedding request**. Under
that burst the *shared* gateway intermittently refused connections
(`ClientConnectorError: Connect call failed`), and OWUI silently **skipped** those files.
A single request always succeeded — it was purely a concurrency/connection-churn problem.

The `litellm` proxy fixes it at the source:
- **Connection pooling / keep-alive** to the gateway — OWUI's many requests are multiplexed
  over a small set of reused connections instead of churning new ones.
- **Retries** (`num_retries: 3`) — transient upstream failures self-heal.
- **Concurrency cap** (`max_parallel_requests: 4` on the embedding deployment) — a bulk
  reindex can't overrun the shared gateway.
- OWUI connects only to the **local** proxy (never refuses), so the fragile mesh hop is
  isolated behind the pool.

Measured effect: a 90-file reindex went from **dozens of connection errors + skipped files**
to **zero**.

### How auth flows
`litellm/config.yaml` sets `master_key: os.environ/DATALAB_API_KEY`. OWUI sends that same key
(`RAG_OPENAI_API_KEY` / `OPENAI_API_KEY = ${DATALAB_API_KEY}`); the proxy validates it, then
forwards upstream using the deployment's configured `api_key` (also `DATALAB_API_KEY`). No new
secret to manage.

### Tuning
Edit `litellm/config.yaml` then `docker compose up -d litellm`:
- Raise/lower `max_parallel_requests` to match the gateway's real concurrency limit.
- `num_retries`, `request_timeout`, `cooldown_time` control resilience.
- Add models under `model_list` to expose more.

> `knowledge-claims` also calls the gateway **through this proxy** (its compose env sets
> `DATALAB_BASE_URL=http://litellm:4000/v1`), so the proxy is the single egress point for
> the whole stack.

## 7. Vector store & embeddings

- **Store:** Open WebUI manages a single `document_chunk` table in the `openwebui` DB
  (`VECTOR_DB=pgvector`). Column type is `vector(EMBEDDING_DIM)` — here **`vector(1024)`**.
- **Dimension is fixed at table creation** from `PGVECTOR_INITIALIZE_MAX_VECTOR_LENGTH`.
  Open WebUI **refuses to resize it** ("Cannot change vector size after initialization…").
- **Changing the embedding model / dimension** therefore requires dropping the table and
  **re-embedding every document** — there is no in-place conversion. Procedure: set the new
  `EMBEDDING_MODEL` / `EMBEDDING_DIM` in `.env` (and mirror the model in `litellm/config.yaml`),
  then:
  ```bash
  docker compose stop open-webui
  docker compose exec -T postgres psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
    -c "DROP TABLE IF EXISTS document_chunk CASCADE;"   # Open WebUI recreates it at the new dim
  docker compose up -d
  # then: Admin Panel → Settings → Documents → Reindex Knowledge Base (re-embeds all files)
  ```
  The source files and collection metadata are preserved, so a reindex regenerates the
  vectors — nothing is re-uploaded by hand.
- **Fresh volume:** `PGVECTOR_INITIALIZE_MAX_VECTOR_LENGTH=${EMBEDDING_DIM}` sizes it
  correctly on first write; `postgres/init/01-init.sql` creates the `vector` extension,
  raises `ivfflat.probes` for recall, and creates the `cognitia_kc` DB.
- **Asymmetric embeddings (optional, ~1–5% gain):** `qwen3-embed-0.6b` is instruction-aware.
  Leave documents plain; prefix queries via `RAG_EMBEDDING_QUERY_PREFIX` (set it in
  `docker-compose.yml` as a double-quoted YAML string so `\n` is a real newline). Keep it
  fixed once indexed. Only the query path changes, so enabling it needs **no** re-embed.

## 8. The three modes

| Mode | Surfaced as | Backed by |
|---|---|---|
| **1 · Chat (RAG)** | "Cognitia Chat" (base `qwen3.6-35b`) | OWUI RAG over attached Knowledge collections. |
| **2 · Document review** | "Cognitia Document Review" (preset on the same base) | Same base + reviewer system prompt; attach a doc per chat. |
| **3 · Knowledge claims** | "Cognitia Knowledge Claims" (Pipe) | `kc_pipe.py` → the `knowledge-claims` service pipeline. |

All three are installed globally by the provisioner and appear in every user's model
dropdown; none is bound to a fixed collection (users attach their own). Details:
[PIPE_INSTALL.md](PIPE_INSTALL.md), [MODE2_REVIEWER_MODEL.md](MODE2_REVIEWER_MODEL.md).

## 9. Provisioning

`owui-provisioner` runs once on `up` (after OWUI is healthy) and is idempotent:
1. Authenticates (`OWUI_TOKEN`, else `OWUI_ADMIN_EMAIL`/`PASSWORD`; on a fresh instance the
   first sign-up becomes admin). Skips gracefully (exit 0) if it can't — never blocks `up`.
2. Installs + enables the functions (`kc_pipe`, `kc_export_action`).
3. Registers the 3 agents: overrides the base model in place as "Cognitia Chat", creates the
   review preset, and labels the KC pipe model. All chat presets carry `max_tokens=LLM_MAX_TOKENS`.
4. Hides every other model the gateway exposes (and the embedding model) so the dropdown shows
   exactly the 3 agents.

> **Base-model changes self-heal.** The provisioner preserves existing presets *except*
> when their base model drifted: if you change `LLM_MODEL` and re-provision, it detects that
> `cognitia_document_review` still points at the old base and recreates it against the new
> one (it leaves everything else, e.g. admin edits, untouched).

## 10. Deploy & operate

### Fresh deploy
```bash
cd cognitia-stack
cp .env.example .env      # set POSTGRES_PASSWORD, WEBUI_SECRET_KEY, DATALAB_API_KEY, OWUI_ADMIN_*
docker compose up -d
docker compose ps         # all healthy
curl -s localhost:${KC_PORT}/health | python -m json.tool   # gateway_reachable: true
```
UI: `http://localhost:${OPEN_WEBUI_PORT}` · KC docs: `http://localhost:${KC_PORT}/docs`.

### Smoke-test the gateway (no stack needed)
```bash
DATALAB_API_KEY=… python scripts/smoke_test.py   # 1 chat completion + 1 embedding (asserts dim 1024)
```

### Changing the embedding model / dimension later
Requires re-embedding — stop OWUI, drop `document_chunk`, restart, then reindex. See the
procedure in [§7](#7-vector-store--embeddings).

### Re-indexing a Knowledge collection
Admin Panel → Settings → Documents → **Reindex Knowledge Base**, or via API:
```bash
TOKEN=$(curl -s -X POST localhost:${OPEN_WEBUI_PORT}/api/v1/auths/signin \
  -H 'Content-Type: application/json' \
  -d "{\"email\":\"$OWUI_ADMIN_EMAIL\",\"password\":\"$OWUI_ADMIN_PASSWORD\"}" | jq -r .token)
curl -s -X POST localhost:${OPEN_WEBUI_PORT}/api/v1/knowledge/reindex \
  -H "Authorization: Bearer $TOKEN" -d '{}'
# Let it run to completion — do NOT interrupt the request, or it stops mid-way.
```

### Health & logs
```bash
docker compose ps
docker compose logs -f litellm          # proxy retries / upstream issues
docker compose logs -f open-webui       # RAG indexing / errors
docker compose exec postgres psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
  -c "SELECT count(*), min(vector_dims(vector)) FROM document_chunk;"
```

## 11. Security notes

- **`.env` is gitignored** and holds the only secret (`DATALAB_API_KEY`) plus DB/session keys.
  Never commit it; `.env.example` carries placeholders only.
- `postgres` and `litellm` publish **no host ports** — reachable only inside the compose
  network.
- Auth: `ENABLE_SIGNUP=true` + `DEFAULT_USER_ROLE=pending` — first registrant is admin, others
  wait for approval. Keep `WEBUI_SECRET_KEY` stable.
- **Production hardening to consider:** set a strong `OWUI_ADMIN_PASSWORD` (the dev default in
  a working `.env` may be weak); optionally wire OIDC/Entra SSO (see [ADMIN_SETUP.md](ADMIN_SETUP.md)).

## 12. Development

```bash
cd knowledge-claims && python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
cd .. && ruff check . && ruff format --check . && mypy knowledge-claims/app && pytest
```
The KC service is sync FastAPI; the LLM client (`app/services/llm.py`) uses the `openai` SDK
against the gateway, sends `max_tokens=LLM_MAX_TOKENS`, and falls back to `reasoning_content`
if the reasoning model returns empty visible content. Tests fake the LLM (no gateway needed).
DB migrations: alembic runs `upgrade head` on container start; add revisions with a SQLite URL
locally (see README).

## 13. Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `ClientConnectorError: Connect call failed` during indexing | Connection churn overwhelming the shared gateway | This is what the `litellm` proxy solves — confirm OWUI's `RAG_OPENAI_API_BASE_URL=http://litellm:4000/v1` and `litellm` is healthy. Tune `max_parallel_requests`. |
| OWUI won't start: `VECTOR_LENGTH X does not match existing … dimension Y` | Embedding dimension changed vs the existing `document_chunk` | Drop + re-embed — see [§7](#7-vector-store--embeddings). |
| Chat answer is **empty** | Reasoning model spent its budget "thinking" | Ensure `LLM_MAX_TOKENS ≥ 8000` (presets + KC). The trace is in `reasoning_content`. |
| "Cognitia Document Review" points at a missing model after `LLM_MODEL` changed | Preset base drifted from the old model | Re-run the provisioner — it self-heals the drift: `docker compose up -d --force-recreate owui-provisioner`. |
| A file is "skipped" with `Duplicate content detected` | OWUI dedup — identical content already indexed | Expected; not a failure. Nothing missing. |
| Reindex stops part-way | The triggering HTTP request was interrupted | Re-trigger and let it run to completion (it's synchronous). |
| `gateway_reachable: false` on `/health` | Host not on the NetBird mesh, or wrong `DATALAB_BASE_URL`/key | Verify `curl -H "Authorization: Bearer $DATALAB_API_KEY" $DATALAB_BASE_URL/models`. |

## 14. Reusing / adapting the stack

- **Different gateway or models:** change `DATALAB_BASE_URL` / `DATALAB_API_KEY` /
  `LLM_MODEL` / `EMBEDDING_MODEL` in `.env`, and mirror the model ids in
  `litellm/config.yaml` (`model_list`). If the embedding **dimension** differs, update
  `EMBEDDING_DIM` and re-embed (§7).
- **Single egress point:** already the case — both Open WebUI and knowledge-claims route
  through the `litellm` proxy, so the proxy is the only thing that talks to the gateway.
- **Add a model to the dropdown:** register it in `litellm/config.yaml`, then add a preset in
  `openwebui/provisioner/provision.py` (or import a JSON under `openwebui/models/`).
- **Scale embedding throughput:** raise `RAG_EMBEDDING_BATCH_SIZE` and
  `litellm` `max_parallel_requests` together, within the gateway's limits.
- **New analysis step (Mode 3):** add a router + domain function in `knowledge-claims/app/`,
  a migration if it persists data, and a keyword branch in `openwebui/functions/kc_pipe.py`.
