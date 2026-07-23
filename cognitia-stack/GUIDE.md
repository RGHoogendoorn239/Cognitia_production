# Cognitia — Complete Guide

Everything you need to **run** the Cognitia stack and to **use** the Cognitia app.

- **Part 1 – Run the stack** (admins/operators): components, connections, bring-up.
- **Part 2 – Use the app** (everyone): a hands-on tutorial with screenshots, including
  how a regular user embeds their own documents and chats with them — privately or shared.

> Deep technical reference (every env var, data flows, troubleshooting, reuse):
> [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

---

# Part 1 — Running the stack

## What it is

Cognitia is a self-hosted, multi-user assistant. It gives you **grounded chat over your
own documents** (RAG), **document review**, and an academic **knowledge-claims** analysis
pipeline — all in [Open WebUI](https://openwebui.com). All AI inference (chat **and**
embeddings) runs on the **HR DataLab shared LLM gateway** (an OpenAI-compatible LiteLLM
endpoint on the lab's NetBird mesh). Nothing model-related runs locally.

## Components & how they connect

Everything runs as one `docker compose` project (`cognitia-stack`):

| Service | What it does | Reachable |
|---|---|---|
| **open-webui** | The app: chat, RAG, users, document collections | `http://localhost:${OPEN_WEBUI_PORT}` |
| **litellm** | Local proxy in front of the gateway (pools connections + retries → reliable bulk embedding) | internal only |
| **postgres** (pgvector) | App data **and** the document vectors (`document_chunk`, 1024-dim) + the KC database | internal only |
| **knowledge-claims** | FastAPI service powering the Knowledge-Claims pipeline | `http://localhost:${KC_PORT}/docs` |
| **owui-provisioner** | One-shot: installs the 3 Cognitia agents on first `up`, then exits | — |

```
 browser ─► open-webui ─► litellm ─► (NetBird mesh) ─► HR DataLab gateway
                │  │                                      qwen3.6-35b (chat)
                │  └─► knowledge-claims ─► litellm ─┘      qwen3-embed-0.6b (embeddings, 1024-dim)
                └─► postgres (app data + pgvector document vectors)
```

Key idea: **only the `litellm` proxy talks to the shared gateway.** Open WebUI connects to
the local proxy (which never refuses connections), so bulk document indexing is reliable.
Full rationale in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#6-the-llm-gateway-and-the-local-proxy).

## Prerequisites

- Docker + Docker Compose.
- The Docker host must be **on the lab NetBird mesh** and able to reach the gateway
  (`DATALAB_BASE_URL`, default `http://100.104.254.98:4000/v1`).
- A gateway API key (`DATALAB_API_KEY`).

Quick connectivity check:
```bash
curl -s -H "Authorization: Bearer $DATALAB_API_KEY" \
  http://100.104.254.98:4000/v1/models | python -m json.tool
```

## Bring it up

```bash
cd cognitia-stack
cp .env.example .env
#   edit .env — set at minimum:
#   POSTGRES_PASSWORD, WEBUI_SECRET_KEY, DATALAB_API_KEY,
#   and OWUI_ADMIN_EMAIL / OWUI_ADMIN_PASSWORD (first admin, auto-created)
docker compose up -d
```

Watch it come healthy:
```bash
docker compose ps
curl -s localhost:${KC_PORT:-8100}/health | python -m json.tool   # gateway_reachable: true
```

Then open **`http://localhost:${OPEN_WEBUI_PORT}`** (this deployment: <http://localhost:3005>).

Optional one-shot gateway smoke test (no stack needed):
```bash
DATALAB_API_KEY=... python scripts/smoke_test.py   # chat + 1024-dim embedding
```

## Day-2 operations (pointers)

- **Change the embedding model/dimension** → you must re-embed everything (drop
  `document_chunk` + reindex): [docs/ARCHITECTURE.md → §7](docs/ARCHITECTURE.md#7-vector-store--embeddings).
- **Re-index a collection** → Admin Panel → Settings → Documents → *Reindex Knowledge Base*.
- **Full config & troubleshooting** → [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

---

# Part 2 — Using Cognitia (tutorial)

## 1. Sign in

Open the app URL. The **first** person to register becomes the admin; everyone else is
created as *pending* and must be approved by an admin (Admin Panel → Users).

![Cognitia sign-in page](docs/images/01-login.png)

## 2. The three agents

Pick an agent from the **model dropdown** (top-left). Cognitia ships exactly three:

![The three Cognitia agents in the model dropdown](docs/images/02-agents-dropdown.png)

| Agent | Use it for |
|---|---|
| **Cognitia Chat** | Ask questions grounded in documents you attach (RAG, with citations). |
| **Cognitia Document Review** | Drop a `.pdf`/`.docx` and get a structured review (summary, gaps, suggestions, score /10). |
| **Cognitia Knowledge Claims** | Academic pipeline: semantic network → CIMO → Toulmin, with Excel/JSON export. |

> ⏳ The chat model is a **reasoning** model — the first reply typically takes **1–2
> minutes** (you'll see *"Thought for a minute"*). That's normal, not a hang.

---

## Tutorial A — Chat with *your own* documents

This is the core workflow: upload your documents into a **Knowledge collection**, then chat
against them. You control who can see each collection.

### Step 1 — Create a knowledge collection

Go to **Workspace → Knowledge** and click **+ New Knowledge**.

![Workspace → Knowledge](docs/images/03-knowledge-workspace.png)

Give it a name and description, and choose its **visibility**:

![Create a knowledge base — name, description, Private/Public](docs/images/04-knowledge-create.png)

- **Private** (default) — *only you* can see and use it. `No access grants. Private to you.`
- **Public** — everyone on the instance can use it.

Click **Create Knowledge**.

### Step 2 — Upload your documents

Open the collection and use the **+** button (top-right of the file list) to upload PDFs,
DOCX, etc. (or drag files in). Each file is chunked and embedded automatically — a large
corpus takes a while to finish indexing.

![A knowledge collection with its files and the + upload button and Access control](docs/images/05-knowledge-collection.png)

### Step 3 — Keep it private, or share it

Click **Access** (top-right of the collection) to open **Access Control**. Keep it
**Private**, make it **Public**, or click **+ Add Access** to share it with specific
**users or groups** (read or write).

![Access Control — Private / Public / Add Access](docs/images/06-knowledge-share.png)

> **Privacy model:** collections are **private to you by default**. Nothing you upload is
> visible to anyone else until you explicitly make it Public or grant access to a
> user/group. Admins manage groups under **Admin Panel → Users → Groups**.

### Step 4 — Ask questions grounded in your documents

1. Select **Cognitia Chat** from the model dropdown.
2. In the message box type **`#`** and pick your collection (or drop a file straight into
   the chat for a one-off).

   ![Typing # shows your collections and files to attach](docs/images/07-attach-collection.png)

3. Ask your question in plain English and send.

Cognitia retrieves the most relevant passages and answers **using only those documents**,
with inline **citations** to the source files. If nothing relevant is found it replies:
*"I cannot assess this based on the available documents."*

![A grounded answer with inline citations and a Sources list](docs/images/09-rag-answer.png)

---

## Tutorial B — Review a document

1. Select **Cognitia Document Review**.
2. Drag a `.pdf`/`.docx` into the chat and send `Review this document.`
   (optionally attach a `#collection` to ground the review against reference material).
3. You get: a short summary → key gaps → concrete suggestions → a score out of 10.

---

## Tutorial C — Knowledge claims (academic pipeline)

Select **Cognitia Knowledge Claims**.

![Cognitia Knowledge Claims start screen](docs/images/08-knowledge-claims.png)

- **Full pipeline** — send concepts:
  ```
  Central: Circular economy
  Related: recycling, supply chain, sustainability
  ```
  It runs Aristoteles (semantic network) → Denyer (CIMO) → Toulmin analysis in one go.
- **Step by step** — start your message with a keyword to run one phase and inspect/edit
  between them: `network:` → `cimo:` → `toulmin:`.
- Attach a `#collection` on the `toulmin:` step to ground the certainty rating in evidence.
- Use the **Export CIMO/Toulmin** button under the reply for **Excel/JSON**.

---

## Quick tips

- **Grounding is strict.** Answers come only from attached context — attach a collection
  (or a file) before asking, or Cognitia will say it can't assess.
- **Citations** map each claim back to a source document — click *Sources* to expand.
- **Private by default.** Your collections are yours until you choose to share them.
- **Be patient on the first token** — the reasoning model thinks before it answers.
