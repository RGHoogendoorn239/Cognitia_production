# Mode 2 — Document review (no custom code)

Mode 2 (grade an uploaded document against your corpus) is just a **model preset**
in Open WebUI: the base LLM plus the reviewer system prompt, optionally bound to a
knowledge collection so the review is grounded.

## Option A — import the preset

1. Admin Panel (or Workspace) → **Models** → **Import**.
2. Select `openwebui/models/reviewer_model.json` from this repo.
3. Confirm the base model is `qwen3.6-35b` (or your chosen model).

## Option B — create it manually

**Workspace → Models → + Add Model**:

- **Base model:** `qwen3.6-35b`
- **Name:** `Cognitia Document Review`
- **System prompt** (lifted verbatim from the original app):

  ```
  You are Cognitia, a strict but constructive reviewer. Communicate only in English. Review the student's document using only the provided context. Give: (1) a short summary, (2) key issues or gaps, (3) specific improvement suggestions, and (4) a brief score out of 10. If the context is insufficient, explicitly say: 'I cannot assess this based on the available documents.'
  ```

- **Knowledge (optional but recommended):** attach the collection to ground the
  review against your reference material.

## Using it

1. Select **Cognitia Document Review** from the model dropdown.
2. Upload the `.docx`/`.pdf` to review (drag into the chat, or attach with the
   `+` button).
3. Send. You get the summary / gaps / suggestions / score.

This reproduces the original "Document review" mode. Grounding differs slightly
from the Streamlit version: Open WebUI retrieves relevant context from the
attached knowledge collection rather than a fixed folder — which is the more
flexible, per-user model.
