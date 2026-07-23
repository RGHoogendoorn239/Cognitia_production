"""Idempotent Open WebUI provisioner for the Cognitia stack.

Installs and enables the Mode-3 functions (kc_pipe, kc_export_action) via the
Open WebUI REST API so a fresh deployment has the knowledge-claims workflow ready
with no manual paste. Safe to run repeatedly.

Auth strategy (in order):
  1. OWUI_TOKEN if provided (e.g. a minted admin token).
  2. Sign in with ADMIN_EMAIL / ADMIN_PASSWORD.
  3. Sign up with those creds — on a fresh instance the first user becomes admin.

Functions are read from FUNCTIONS_DIR; the file stem is the function id.
"""

from __future__ import annotations

import os
import pathlib
import sys
import time

import httpx

OWUI_URL = os.environ.get("OWUI_URL", "http://open-webui:8080").rstrip("/")
TOKEN = os.environ.get("OWUI_TOKEN", "").strip()
ADMIN_NAME = os.environ.get("ADMIN_NAME", "Admin")
ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "").strip()
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "").strip()
FUNCTIONS_DIR = pathlib.Path(os.environ.get("FUNCTIONS_DIR", "/functions"))

# function id -> (display name, description). id must be a valid Python identifier.
SPECS = {
    "kc_pipe": (
        "Cognitia Knowledge Claims",
        "Aristoteles -> Denyer -> Toulmin knowledge-claims phases as selectable models.",
    ),
    "kc_export_action": (
        "Export CIMO/Toulmin",
        "Export a Toulmin analysis to Excel and JSON.",
    ),
}
# Types that should be global (apply across all models / all users).
GLOBAL_TYPES = {"action", "filter"}


# Base LLM / embedding ids (must match the model ids Open WebUI registers).
def _model_id(mid: str) -> str:
    # Models come from the OpenAI-compatible DataLab gateway, so Open WebUI registers
    # them by their raw id (e.g. "qwen3.6-35b") — used verbatim, no ":latest" tag.
    return mid


_LLM = os.environ.get("LLM_MODEL", "qwen3.6-35b")
BASE_MODEL = _model_id(_LLM)
_EMBED = os.environ.get("EMBEDDING_MODEL", "qwen3-embed-0.6b")
EMBED_MODEL = _model_id(_EMBED)
# qwen3.6-35b is a reasoning model: without a generous completion budget the visible
# answer can be empty while it "thinks". Applied as each chat preset's max_tokens.
_MAX_TOKENS = int(os.environ.get("LLM_MAX_TOKENS", "8000"))

# System prompts lifted verbatim from the original app. Models are NOT bound to any
# knowledge base — users attach their own documents per chat. function_calling=legacy
# forces direct context-injection RAG (not agentic KB-discovery tools).
_CHAT_SYS = (
    "You are Cognitia, a helpful chatbot for technical business administration. "
    "Communicate only in English. Use only the provided context. "
    "If the context is insufficient to answer, explicitly say: "
    "'I cannot assess this based on the available documents.'"
)
_REVIEW_SYS = (
    "You are Cognitia, a strict but constructive reviewer. "
    "Communicate only in English. Review the student's document using only the provided context. "
    "Give: (1) a short summary, (2) key issues or gaps, "
    "(3) specific improvement suggestions, and (4) a brief score out of 10. "
    "If the context is insufficient, explicitly say: "
    "'I cannot assess this based on the available documents.'"
)
_CHAT_DESC = (
    "RAG chat over YOUR documents. First attach a collection with # (or drop a file), then ask. "
    "Answers use only the provided context and include citations."
)
_REVIEW_DESC = (
    "Upload a document (.docx/.pdf) for a structured review: summary, gaps, suggestions, score /10. "
    "Tip: after attaching, pick the full-document / entire-document option so the whole file is read."
)
_KC_DESC = (
    "Academic knowledge-claims workflow: Aristoteles -> Denyer -> Toulmin. Send concepts "
    "(Central:/Related:) for the full pipeline, or start with network: / cimo: / toulmin: for one step. "
    "Use the Export button under the reply for Excel/JSON."
)
_CHAT_SUG = [
    {
        "title": ["Summarize a topic", "from your documents"],
        "content": "Summarize what my documents say about wicked problems.",
    },
    {"title": ["Compare sources", "on a concept"], "content": "Compare how my documents treat complexity."},
    {
        "title": ["Key arguments", "in the literature"],
        "content": "What are the key arguments about the Socratic method in organizations?",
    },
]
_REVIEW_SUG = [
    {"title": ["Review the attached", "document"], "content": "Review this document."},
    {
        "title": ["Review with focus", "on argumentation"],
        "content": "Review this document; focus on structure, argumentation and evidence.",
    },
]
_KC_SUG = [
    {
        "title": ["Run full pipeline", "from concepts"],
        "content": "Central: Circular economy\nRelated: recycling, supply chain",
    },
    {
        "title": ["Step 1 only", "semantic network"],
        "content": "network: Central: Wicked problems / Related: complexity, stakeholders, design thinking",
    },
    {"title": ["Then run", "cimo: and toulmin:"], "content": "cimo:"},
]


def _die(msg: str) -> None:
    print(f"[provisioner] ERROR: {msg}", file=sys.stderr)
    sys.exit(1)


def wait_health(client: httpx.Client) -> None:
    for _ in range(90):
        try:
            if client.get(f"{OWUI_URL}/health").status_code == 200:
                print("[provisioner] Open WebUI is up.")
                return
        except httpx.HTTPError:
            pass
        time.sleep(2)
    _die("Open WebUI did not become healthy in time.")


def get_token(client: httpx.Client) -> str | None:
    """Return an admin token, or None to skip provisioning gracefully.

    Returning None (rather than exiting non-zero) keeps this one-shot service from
    ever breaking `docker compose up` — e.g. on an instance whose admin was created
    manually with credentials not present here.
    """
    if TOKEN:
        print("[provisioner] Using provided OWUI_TOKEN.")
        return TOKEN
    if not (ADMIN_EMAIL and ADMIN_PASSWORD):
        print("[provisioner] No OWUI_TOKEN and no OWUI_ADMIN_EMAIL/OWUI_ADMIN_PASSWORD set — skipping.")
        print("[provisioner] Set those in .env to auto-provision Mode 3 on a fresh deployment.")
        return None

    r = client.post(f"{OWUI_URL}/api/v1/auths/signin", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    if r.status_code == 200:
        print(f"[provisioner] Signed in as {ADMIN_EMAIL}.")
        return r.json()["token"]

    r = client.post(
        f"{OWUI_URL}/api/v1/auths/signup",
        json={"name": ADMIN_NAME, "email": ADMIN_EMAIL, "password": ADMIN_PASSWORD},
    )
    if r.status_code == 200:
        data = r.json()
        if data.get("role") != "admin":
            print("[provisioner] Signed up but not admin (an admin already exists with other credentials) — skipping.")
            print("[provisioner] Provide OWUI_TOKEN or matching admin creds to (re)provision.")
            return None
        print(f"[provisioner] Created first admin {ADMIN_EMAIL}.")
        return data["token"]

    print(f"[provisioner] Could not authenticate (signin+signup failed, last {r.status_code}) — skipping.")
    return None


def provision(client: httpx.Client, headers: dict) -> None:
    for fid, (name, desc) in SPECS.items():
        path = FUNCTIONS_DIR / f"{fid}.py"
        if not path.exists():
            print(f"[provisioner] skip {fid}: {path} not found")
            continue
        content = path.read_text(encoding="utf-8")
        body = {"id": fid, "name": name, "content": content, "meta": {"description": desc, "manifest": {}}}

        existing = client.get(f"{OWUI_URL}/api/v1/functions/id/{fid}", headers=headers)
        if existing.status_code == 200 and existing.json():
            upd = client.post(f"{OWUI_URL}/api/v1/functions/id/{fid}/update", headers=headers, json=body)
            print(f"[provisioner] updated {fid} ({upd.status_code})")
        else:
            created = client.post(f"{OWUI_URL}/api/v1/functions/create", headers=headers, json=body)
            if created.status_code != 200:
                print(
                    f"[provisioner] ERROR creating {fid}: {created.status_code} {created.text[:300]}", file=sys.stderr
                )
                continue
            print(f"[provisioner] created {fid} (type={created.json().get('type')})")

        fn = client.get(f"{OWUI_URL}/api/v1/functions/id/{fid}", headers=headers).json()
        if not fn.get("is_active"):
            client.post(f"{OWUI_URL}/api/v1/functions/id/{fid}/toggle", headers=headers)
            print(f"[provisioner] activated {fid}")
        if fn.get("type") in GLOBAL_TYPES and not fn.get("is_global"):
            client.post(f"{OWUI_URL}/api/v1/functions/id/{fid}/toggle/global", headers=headers)
            print(f"[provisioner] set global {fid}")
    print("[provisioner] functions done.")


def _upsert_model(client: httpx.Client, headers: dict, body: dict, label: str) -> None:
    existing = client.get(f"{OWUI_URL}/api/v1/models/model", headers=headers, params={"id": body["id"]})
    if existing.status_code == 200 and existing.json():
        current = existing.json()
        # Self-heal base-model drift: if LLM_MODEL changed since the last provision, a
        # persisted preset (e.g. cognitia_document_review) would still point at the OLD
        # base model — which no longer exists on the gateway, so the agent breaks.
        # Recreate it in that case; otherwise leave existing (admin edits) untouched.
        if current.get("base_model_id") == body.get("base_model_id"):
            print(f"[provisioner] model {body['id']} exists — leaving as is ({label})")
            return
        d = client.post(f"{OWUI_URL}/api/v1/models/model/delete", headers=headers, json={"id": body["id"]})
        print(
            f"[provisioner] {body['id']}: base drifted "
            f"({current.get('base_model_id')} -> {body.get('base_model_id')}); recreating "
            f"(delete {d.status_code}) ({label})"
        )
    r = client.post(f"{OWUI_URL}/api/v1/models/create", headers=headers, json=body)
    ok = r.status_code == 200
    print(f"[provisioner] {label}: {body['id']} -> {r.status_code}" + ("" if ok else " " + r.text[:200]))


def provision_models(client: httpx.Client, headers: dict) -> None:
    # Exactly 3 dropdown agents, none bound to a fixed collection:
    # 1) The base LLM BECOMES "Cognitia Chat" (override in place → no raw base entry left),
    _upsert_model(
        client,
        headers,
        {
            "id": BASE_MODEL,
            "base_model_id": None,
            "name": "Cognitia Chat",
            "params": {"system": _CHAT_SYS, "function_calling": "legacy", "max_tokens": _MAX_TOKENS},
            "meta": {"description": _CHAT_DESC, "capabilities": {"citations": True}, "suggestion_prompts": _CHAT_SUG},
            "is_active": True,
        },
        "chat (base override)",
    )
    # 2) Document Review = a preset on the same base,
    _upsert_model(
        client,
        headers,
        {
            "id": "cognitia_document_review",
            "base_model_id": BASE_MODEL,
            "name": "Cognitia Document Review",
            "params": {"system": _REVIEW_SYS, "function_calling": "legacy", "max_tokens": _MAX_TOKENS},
            "meta": {
                "description": _REVIEW_DESC,
                "capabilities": {"citations": True},
                "suggestion_prompts": _REVIEW_SUG,
            },
            "is_active": True,
        },
        "review",
    )
    # 3) Knowledge Claims = a model row over the pipe (carries the start-screen meta),
    _upsert_model(
        client,
        headers,
        # base_model_id=None OVERRIDES the pipe-registered model in place so this meta
        # applies. (With base_model_id set, OWUI skips it as a duplicate id and the meta
        # is ignored — which is why the description/suggestions didn't show up.)
        {
            "id": "kc_pipe.knowledge_claims",
            "base_model_id": None,
            "name": "Cognitia Knowledge Claims",
            "params": {},
            "meta": {"description": _KC_DESC, "suggestion_prompts": _KC_SUG},
            "is_active": True,
        },
        "knowledge-claims",
    )
    # 4) Hide the embedding model from the chat dropdown (base_model_id=None + inactive removes it).
    _upsert_model(
        client,
        headers,
        {"id": EMBED_MODEL, "base_model_id": None, "name": _EMBED, "params": {}, "meta": {}, "is_active": False},
        "hide-embedding",
    )
    print("[provisioner] models done.")


def hide_other_models(client: httpx.Client, headers: dict, keep_ids: set[str]) -> None:
    """Deactivate every base model the LLM backend exposes that isn't one of our
    Cognitia agents, so the chat dropdown shows exactly those three.

    The gateway surfaces all its models as selectable chat models; this hides the
    rest with the same base_model_id=None + is_active=False trick used for the
    embedding model. Best-effort: never blocks provisioning.
    """
    try:
        r = client.get(f"{OWUI_URL}/api/models", headers=headers)
        if r.status_code != 200:
            print(f"[provisioner] hide-others: could not list models ({r.status_code}) — skipping")
            return
        payload = r.json()
        items = payload.get("data", payload) if isinstance(payload, dict) else payload
    except (httpx.HTTPError, ValueError) as exc:
        print(f"[provisioner] hide-others: {exc} — skipping")
        return

    for m in items or []:
        if not isinstance(m, dict):
            continue
        mid = m.get("id")
        if not mid or mid in keep_ids:
            continue
        _upsert_model(
            client,
            headers,
            {
                "id": mid,
                "base_model_id": None,
                "name": m.get("name") or mid,
                "params": {},
                "meta": {},
                "is_active": False,
            },
            f"hide {mid}",
        )
    print("[provisioner] extra models hidden.")


def main() -> None:
    if not FUNCTIONS_DIR.exists():
        _die(f"FUNCTIONS_DIR {FUNCTIONS_DIR} does not exist.")
    with httpx.Client(timeout=30.0) as client:
        wait_health(client)
        token = get_token(client)
        if token is None:
            print("[provisioner] Skipped (no admin token). Exiting 0.")
            return
        headers = {"Authorization": f"Bearer {token}"}
        provision(client, headers)
        provision_models(client, headers)
        # Keep only the 3 Cognitia agents in the dropdown; hide every other hub model.
        hide_other_models(
            client,
            headers,
            keep_ids={BASE_MODEL, "cognitia_document_review", "kc_pipe.knowledge_claims"},
        )


if __name__ == "__main__":
    main()
