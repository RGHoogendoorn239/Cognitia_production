# The 3 Cognitia agents in Open WebUI

The three original modes appear as **three general models in the chat dropdown** —
none is tied to a fixed knowledge base; each user attaches their own documents.

| Dropdown model | Original mode | What it is |
|----------------|---------------|------------|
| **Cognitia Chat** | Chat (RAG) | A model preset (base `qwen3.6-35b`) with the chat prompt. |
| **Cognitia Document Review** | Document review | A model preset with the reviewer prompt. |
| **Cognitia Knowledge Claims** | Knowledge claims | A Pipe function → the `knowledge-claims` FastAPI service. |

> Installed **once, globally, by an admin — not per user.** Every user then sees
> all three. Nothing for end users to import.

## Option A — automatic (recommended)

The `owui-provisioner` service installs all three on `docker compose up -d`:
the KC Pipe + export Action (Functions) **and** the Chat + Document Review model
presets. On a fresh deploy, set admin creds in `.env` first:

```bash
OWUI_ADMIN_NAME=Admin
OWUI_ADMIN_EMAIL=admin@yourorg.com
OWUI_ADMIN_PASSWORD=a-strong-password
```

The provisioner creates that admin and installs everything — idempotent, and it
skips gracefully if creds are absent.

To provision an **existing** instance whose admin password you don't have, mint a
token and pass it as `OWUI_TOKEN`:

```bash
ADMIN_ID=$(docker compose exec -T -e PGPASSWORD="$POSTGRES_PASSWORD" postgres \
  psql -U cognitia -d openwebui -t -c "SELECT id FROM \"user\" WHERE role='admin' ORDER BY created_at LIMIT 1;" | tr -d '[:space:]')
OWUI_TOKEN=$(docker compose exec -T open-webui python -c \
  "from open_webui.utils.auth import create_token; print(create_token({'id':'$ADMIN_ID'}))" | tr -d '[:space:]')
# set OWUI_TOKEN in .env (or pass inline), then: docker compose up -d owui-provisioner
```

## Option B — manual (fallback)

- **Functions** (Admin Panel → Functions → +): paste `openwebui/functions/kc_pipe.py`
  and `openwebui/functions/kc_export_action.py`, Save, toggle on.
- **Models** (Workspace → Models → Import): import `openwebui/models/cognitia_chat.json`
  and `openwebui/models/reviewer_model.json`.

## Using each agent (attach your own documents)

None of the agents is bound to a collection. Per chat you either type `#` and pick
one of **your** Knowledge collections, or drop a file straight into the chat box.

### Cognitia Chat
Ask questions grounded in what you attach. Answers come only from the provided
context (with citations); if nothing relevant is attached it says "I cannot assess
this based on the available documents."

### Cognitia Document Review
Drop a `.docx`/`.pdf` into the chat and send. Returns summary → gaps → suggestions
→ score /10.

### Cognitia Knowledge Claims (one model, three agents inside)
By default, sending concepts runs the **full pipeline** (Aristoteles → Denyer →
Toulmin) and returns a single report. To run **one step at a time** (inspect/edit
between them, like the original radio), start your message with a keyword:

1. `network: Central: Sustainable business / Related: circular economy, CSR` → semantic network.
2. Inspect/edit, then `cimo:` (reads the previous message, or paste an edited network after it) → CIMO conjectures.
3. `toulmin:` → analysis + knowledge levels. Attach a `#collection` or evidence
   docs to ground the certainty level. Then click the **Export CIMO/Toulmin**
   action under the message for Excel/JSON.

Keywords: `network:`/`aristoteles:`, `cimo:`/`denyer:`, `toulmin:`/`analysis:`,
`pipeline:` (default). Edit-vs-continue threshold: pipe Valve `EDIT_DETECT_MIN_CHARS`.

## Service URL (Valve)
Both functions have a `KC_API_BASE_URL` Valve, defaulting to the compose service
name `http://knowledge-claims:8100`. Correct for this stack; change only if you run
the service elsewhere.
