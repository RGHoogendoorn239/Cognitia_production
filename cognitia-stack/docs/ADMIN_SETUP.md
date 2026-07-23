# Admin setup & user management

User management is provided by **Open WebUI** — there is no custom auth code.

## First run: become the admin

The stack is configured (in `docker-compose.yml`) with:

```
ENABLE_SIGNUP=true
DEFAULT_USER_ROLE=pending
```

1. Open `http://localhost:${OPEN_WEBUI_PORT}` (default `3000`; this deploy uses `3005`) and click **Sign up**.
2. The **first** account created becomes the **admin** automatically.
3. Every subsequent sign-up is created with the `pending` role and **cannot use
   the app** until you approve it.

> Keep `WEBUI_SECRET_KEY` stable (set it in `.env`). If it changes, existing
> sessions are invalidated.

## Approving / managing users

As admin: **Admin Panel → Users**.

- Approve a `pending` user by changing their role to **user**.
- Promote to **admin**, or deactivate, from the same screen.
- **Groups** (Admin Panel → Users → Groups) let you grant shared access to
  models and knowledge collections, with per-group Read/Write control.

## Roles

| Role | Can |
|------|-----|
| `admin` | Everything, incl. creating models/functions/tools, managing users. |
| `user` | Chat, create own knowledge collections, use shared resources. |
| `pending` | Nothing until approved. |

## Locking down sign-up (optional)

- To require an admin to create every account, set `ENABLE_SIGNUP=false` and add
  users from **Admin Panel → Users → +**.
- Leaving `ENABLE_SIGNUP=true` with `DEFAULT_USER_ROLE=pending` is the
  recommended balance: people can self-register but stay gated until approved.

## Corporate SSO (optional, later)

Open WebUI supports OIDC/Microsoft Entra. To wire it up later, add to the
`open-webui` service environment (and register an OAuth app):

```
ENABLE_OAUTH_SIGNUP=true
MICROSOFT_CLIENT_ID=...
MICROSOFT_CLIENT_SECRET=...
MICROSOFT_CLIENT_TENANT_ID=...
```

Optionally map roles/groups with `ENABLE_OAUTH_ROLE_MANAGEMENT` /
`ENABLE_OAUTH_GROUP_MANAGEMENT`.

## Documents (per user)

Each user manages their own documents under **Workspace → Knowledge**:

- **+ New Knowledge** creates a collection; upload PDFs/DOCX/etc.
- Visibility per collection: **Private** (just them), **Group**, or **Public**.
- Attach a collection to a model (Workspace → Models → Edit) or reference it in
  chat with `#collection-name`.

Documents are embedded via the HR DataLab gateway (`qwen3-embed-0.6b`, 1024-dim)
and stored as vectors in Postgres (pgvector). File blobs live in the `openwebui`
volume (`/app/backend/data`).
