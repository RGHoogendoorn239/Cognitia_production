# Cognitia Chatbot
# By Raymond Hoogendoorn
# Copyright 2026

import json
import os
import pickle
import urllib.error
import urllib.request
from typing import Dict, List, Tuple

import numpy as np
import streamlit as st
from PyPDF2 import PdfReader

try:
    from docx import Document
except Exception:
    Document = None

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
LLM_MODEL = os.getenv("LLM_MODEL", "llama3")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "nomic-embed-text")

BASE_DIR = os.path.dirname(__file__)
PARENT_DIR = os.path.dirname(BASE_DIR)
GRANDPARENT_DIR = os.path.dirname(PARENT_DIR)

CACHE_DIR = os.path.join(BASE_DIR, ".rag_cache")
CACHE_META_PATH = os.path.join(CACHE_DIR, "meta.json")
CACHE_CHUNKS_PATH = os.path.join(CACHE_DIR, "chunks.pkl")
CACHE_EMBEDDINGS_PATH = os.path.join(CACHE_DIR, "embeddings.npy")
CACHE_NORMS_PATH = os.path.join(CACHE_DIR, "norms.npy")
CHUNK_SIZE = 1200
CHUNK_OVERLAP = 200


def _normalize_dir(path: str) -> str:
    """Normalize a directory path so it stays portable across environments."""
    return os.path.normpath(os.path.abspath(os.path.expanduser(path.strip())))


def _first_existing_dir(candidates: List[str]) -> str | None:
    for path in candidates:
        normalized = _normalize_dir(path)
        if os.path.isdir(normalized):
            return normalized
    return None


def _load_cached_roots() -> List[str] | None:
    """
    If an existing RAG cache is present, reuse its configured roots so we
    don't discard a valid cache when the code is moved to a new folder.
    """
    try:
        if os.path.isfile(CACHE_META_PATH):
            with open(CACHE_META_PATH, "r", encoding="utf-8") as f:
                meta = json.load(f)
            roots = meta.get("roots")
            if isinstance(roots, list) and roots:
                # Keep only existing directories; cached absolute paths from another
                # machine should not override local project-relative defaults.
                existing_roots = []
                for root in roots:
                    if not isinstance(root, str):
                        continue
                    normalized = _normalize_dir(root)
                    if os.path.isdir(normalized):
                        existing_roots.append(normalized)
                if existing_roots:
                    return existing_roots
    except Exception:
        # If anything goes wrong, just fall back to normal detection.
        pass
    return None


_cached_roots = _load_cached_roots()
if _cached_roots:
    PDF_ROOTS = _cached_roots
else:
    # Wisdom documents: support backend-local, project-local, and shared parent folder
    _wisdom_dir = _first_existing_dir(
        [
            os.path.join(BASE_DIR, "Wisdom documents"),
            os.path.join(PARENT_DIR, "Wisdom documents"),
            os.path.join(GRANDPARENT_DIR, "Wisdom documents"),
            os.path.join(PARENT_DIR, "Wisdom documents - backup"),
            os.path.join(GRANDPARENT_DIR, "Wisdom documents - backup"),
        ]
    )
    if _wisdom_dir is None:
        _wisdom_dir = os.path.join(BASE_DIR, "Wisdom documents")

    PDF_ROOTS = [
        _wisdom_dir,
    ]


# Knowledge claims: support backend-local, project-local, and shared parent folder
_kc_dir = _first_existing_dir(
    [
        os.path.join(BASE_DIR, "Knowledge claims"),
        os.path.join(PARENT_DIR, "Knowledge claims"),
        os.path.join(GRANDPARENT_DIR, "Knowledge claims"),
    ]
)
if _kc_dir is None:
    _kc_dir = os.path.join(BASE_DIR, "Knowledge claims")

KNOWLEDGE_CLAIMS_DIR = _kc_dir
# Hiërarchie uit map Knowledge claims (2025 11 13 kennisclaims_hierarchie.xlsx) indien aanwezig
DEFAULT_HIERARCHY_XLSX = os.path.join(KNOWLEDGE_CLAIMS_DIR, "2025 11 13 kennisclaims_hierarchie.xlsx")


def ollama_request(endpoint: str, payload: dict) -> dict:
    url = f"{OLLAMA_BASE_URL}{endpoint}"
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as resp:
            response = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.HTTPError, urllib.error.URLError) as exc:
        raise RuntimeError(f"Ollama request failed: {exc}") from exc
    if isinstance(response, dict) and response.get("error"):
        raise RuntimeError(f"Ollama error: {response['error']}")
    return response


def call_llm(messages, temperature: float = 0.4) -> str:
    response = ollama_request(
        "/api/chat",
        {
            "model": LLM_MODEL,
            "messages": messages,
            "options": {"temperature": temperature},
            "stream": False,
        },
    )
    return response.get("message", {}).get("content", "").strip()


def check_model_connections() -> Tuple[bool, str, bool, str]:
    """
    Checks Ollama reachability and availability of the LLM and embedding models.
    Returns:
    - llm_ok, llm_message
    - embedding_ok, embedding_message
    """
    try:
        req = urllib.request.Request(f"{OLLAMA_BASE_URL}/api/tags", method="GET")
        with urllib.request.urlopen(req, timeout=3) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        base_msg = (
            f"Could not reach Ollama at {OLLAMA_BASE_URL}. Details: {exc}"
        )
        return (
            False,
            f"LLM connection failed. {base_msg}",
            False,
            f"Embedding connection failed. {base_msg}",
        )

    models = payload.get("models", []) if isinstance(payload, dict) else []
    available = {m.get("name", "").split(":")[0] for m in models if isinstance(m, dict)}

    llm_ok = LLM_MODEL in available
    embedding_ok = EMBEDDING_MODEL in available

    if llm_ok:
        llm_msg = "LLM connection is active."
    else:
        llm_msg = (
            f"LLM model '{LLM_MODEL}' is not installed. "
            f"Install with: ollama pull {LLM_MODEL}"
        )

    if embedding_ok:
        embedding_msg = "Embedding model connection is active."
    else:
        embedding_msg = (
            f"Embedding model '{EMBEDDING_MODEL}' is not installed. "
            f"Install with: ollama pull {EMBEDDING_MODEL}"
        )

    return llm_ok, llm_msg, embedding_ok, embedding_msg


def list_pdf_files(roots: List[str]) -> List[str]:
    pdfs: List[str] = []
    for root in roots:
        if not os.path.isdir(root):
            continue
        for base, _, files in os.walk(root):
            for name in files:
                if name.lower().endswith(".pdf"):
                    pdfs.append(os.path.join(base, name))
    return pdfs


def extract_pdf_text(path: str) -> str:
    reader = PdfReader(path)
    pages = []
    for page in reader.pages:
        text = page.extract_text() or ""
        pages.append(text)
    return "\n".join(pages)


def get_pdf_metadata(path: str) -> Dict[str, str]:
    """Extracts title and author(s) from PDF metadata, if available."""
    try:
        reader = PdfReader(path)
        info = getattr(reader, "metadata", None) or getattr(reader, "documentInfo", None) or {}
        title = ""
        authors = ""
        if isinstance(info, dict):
            title = (info.get("/Title") or info.get("title") or "") or ""
            authors = (info.get("/Author") or info.get("author") or "") or ""
        else:
            title = getattr(info, "title", "") or ""
            authors = getattr(info, "author", "") or ""
        return {
            "title": str(title).strip(),
            "authors": str(authors).strip(),
        }
    except Exception:
        return {"title": "", "authors": ""}


def clean_text(text: str) -> str:
    return " ".join(text.replace("\t", " ").split())


def split_text(text: str, chunk_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> List[str]:
    chunks = []
    start = 0
    length = len(text)
    while start < length:
        end = min(start + chunk_size, length)
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        start += max(chunk_size - overlap, 1)
    return chunks


def embed_texts(
    texts: List[str],
    batch_size: int = 64,
    progress_bar: "st.delta_generator.DeltaGenerator | None" = None,
) -> np.ndarray:
    all_embeddings = []
    total = max(len(texts), 1)
    for idx, text in enumerate(texts, start=1):
        response = ollama_request(
            "/api/embeddings",
            {"model": EMBEDDING_MODEL, "prompt": text},
        )
        embedding = response.get("embedding", [])
        if not embedding:
            raise RuntimeError(
                "Embedding response is empty. Check that the embedding model is installed "
                f"(ollama pull {EMBEDDING_MODEL})."
            )
        all_embeddings.append(embedding)
        if progress_bar is not None:
            progress_bar.progress(
                idx / total,
                text=f"Creating embeddings... {idx}/{total}",
            )
    embeddings = np.array(all_embeddings, dtype=np.float32)
    if embeddings.ndim == 1 and embeddings.size > 0:
        embeddings = embeddings.reshape(1, -1)
    return embeddings


def get_file_signature(path: str) -> Dict[str, float]:
    stat = os.stat(path)
    return {"mtime": stat.st_mtime, "size": stat.st_size}


def load_cache(
    roots: List[str],
) -> Tuple[List[dict], np.ndarray, np.ndarray, Dict[str, Dict[str, float]], bool]:
    if not os.path.exists(CACHE_META_PATH):
        return [], np.array([], dtype=np.float32), np.array([], dtype=np.float32), {}, False

    try:
        with open(CACHE_META_PATH, "r", encoding="utf-8") as f:
            meta = json.load(f)
        if (
            meta.get("embedding_model") != EMBEDDING_MODEL
            or meta.get("chunk_size") != CHUNK_SIZE
            or meta.get("chunk_overlap") != CHUNK_OVERLAP
            or meta.get("roots") != roots
        ):
            return [], np.array([], dtype=np.float32), np.array([], dtype=np.float32), {}, False

        with open(CACHE_CHUNKS_PATH, "rb") as f:
            chunks = pickle.load(f)
        embeddings = np.load(CACHE_EMBEDDINGS_PATH)
        norms = np.load(CACHE_NORMS_PATH)
        if embeddings.ndim == 1 and embeddings.size > 0:
            embeddings = embeddings.reshape(1, -1)
        if norms.ndim != 1 or norms.size != embeddings.shape[0]:
            norms = np.linalg.norm(embeddings, axis=1) if embeddings.size else np.array([], dtype=np.float32)
        return chunks, embeddings, norms, meta.get("files", {}), True
    except Exception:
        return [], np.array([], dtype=np.float32), np.array([], dtype=np.float32), {}, False


def save_cache(
    chunks: List[dict],
    embeddings: np.ndarray,
    norms: np.ndarray,
    files_meta: Dict[str, Dict[str, float]],
    roots: List[str],
) -> None:
    os.makedirs(CACHE_DIR, exist_ok=True)
    meta = {
        "embedding_model": EMBEDDING_MODEL,
        "chunk_size": CHUNK_SIZE,
        "chunk_overlap": CHUNK_OVERLAP,
        "files": files_meta,
        "roots": roots,
    }
    with open(CACHE_META_PATH, "w", encoding="utf-8") as f:
        json.dump(meta, f)
    with open(CACHE_CHUNKS_PATH, "wb") as f:
        pickle.dump(chunks, f)
    np.save(CACHE_EMBEDDINGS_PATH, embeddings)
    np.save(CACHE_NORMS_PATH, norms)


def build_rag_index(roots: List[str]) -> Tuple[List[dict], np.ndarray, np.ndarray]:
    normalized_roots = [_normalize_dir(r) for r in roots if isinstance(r, str) and r.strip()]
    if not normalized_roots:
        normalized_roots = roots

    pdf_paths = list_pdf_files(normalized_roots)
    current_files = {path: get_file_signature(path) for path in pdf_paths}

    cached_chunks, cached_embeddings, cached_norms, cached_files, cache_ok = load_cache(normalized_roots)

    removed_files = set(cached_files) - set(current_files)
    modified_files = [
        path for path in current_files if cached_files.get(path) != current_files[path]
    ]
    new_files = [path for path in current_files if path not in cached_files]

    rebuild_full = not cache_ok or removed_files or modified_files

    if rebuild_full:
        chunks: List[dict] = []
        progress = st.progress(0, text="Loading PDFs...")
        total_pdfs = max(len(pdf_paths), 1)

        for idx, path in enumerate(pdf_paths, start=1):
            meta = get_pdf_metadata(path)
            raw_text = extract_pdf_text(path)
            cleaned = clean_text(raw_text)
            for chunk in split_text(cleaned):
                chunks.append(
                    {
                        "text": chunk,
                        "source": os.path.basename(path),
                        "title": meta.get("title", ""),
                        "authors": meta.get("authors", ""),
                    }
                )
            progress.progress(idx / total_pdfs, text=f"Loading PDFs... {idx}/{total_pdfs}")

        if not chunks:
            progress.progress(1.0, text="No PDF files found.")
            save_cache(
                [],
                np.array([], dtype=np.float32),
                np.array([], dtype=np.float32),
                current_files,
                normalized_roots,
            )
            return [], np.array([], dtype=np.float32), np.array([], dtype=np.float32)

        progress.progress(1.0, text="Preparing embeddings...")
        progress_embeddings = st.progress(0, text="Creating embeddings...")
        try:
            embeddings = embed_texts([c["text"] for c in chunks], progress_bar=progress_embeddings)
        except RuntimeError as exc:
            st.error(str(exc))
            return [], np.array([], dtype=np.float32), np.array([], dtype=np.float32)
        progress_embeddings.progress(1.0, text="Embeddings ready")
        norms = np.linalg.norm(embeddings, axis=1) if embeddings.size else np.array([], dtype=np.float32)
        save_cache(chunks, embeddings, norms, current_files, normalized_roots)
        return chunks, embeddings, norms

    if not new_files:
        return cached_chunks, cached_embeddings, cached_norms

    progress = st.progress(0, text="Loading new PDFs...")
    total_pdfs = max(len(new_files), 1)

    new_chunks: List[dict] = []
    for idx, path in enumerate(new_files, start=1):
        meta = get_pdf_metadata(path)
        raw_text = extract_pdf_text(path)
        cleaned = clean_text(raw_text)
        for chunk in split_text(cleaned):
            new_chunks.append(
                {
                    "text": chunk,
                    "source": os.path.basename(path),
                    "title": meta.get("title", ""),
                    "authors": meta.get("authors", ""),
                }
            )
        progress.progress(idx / total_pdfs, text=f"Loading new PDFs... {idx}/{total_pdfs}")

    if not new_chunks:
        save_cache(cached_chunks, cached_embeddings, cached_norms, current_files, normalized_roots)
        return cached_chunks, cached_embeddings, cached_norms

    progress.progress(1.0, text="Preparing embeddings...")
    progress_embeddings = st.progress(0, text="Creating embeddings...")
    try:
        new_embeddings = embed_texts([c["text"] for c in new_chunks], progress_bar=progress_embeddings)
    except RuntimeError as exc:
        st.error(str(exc))
        return cached_chunks, cached_embeddings, cached_norms
    progress_embeddings.progress(1.0, text="Embeddings ready")

    chunks = cached_chunks + new_chunks
    embeddings = np.vstack([cached_embeddings, new_embeddings])
    norms = np.linalg.norm(embeddings, axis=1) if embeddings.size else np.array([], dtype=np.float32)
    save_cache(chunks, embeddings, norms, current_files, normalized_roots)
    return chunks, embeddings, norms


def retrieve_context(
    query: str,
    chunks: List[dict],
    embeddings: np.ndarray,
    norms: np.ndarray,
    top_k: int = 4,
    min_score: float = 0.25,
) -> Tuple[str, List[str], float]:
    if not chunks or embeddings.size == 0 or norms.size == 0:
        return "", [], 0.0

    response = ollama_request(
        "/api/embeddings",
        {"model": EMBEDDING_MODEL, "prompt": query},
    )
    q_embedding = response.get("embedding", [])
    if not q_embedding:
        return "", [], 0.0
    q_vec = np.array(q_embedding, dtype=np.float32)
    q_norm = np.linalg.norm(q_vec) + 1e-10

    scores = (embeddings @ q_vec) / (norms * q_norm + 1e-10)
    top_indices = np.argsort(scores)[::-1][:top_k]
    top_scores = scores[top_indices]
    best_score = float(top_scores[0]) if len(top_scores) else 0.0

    if best_score < min_score:
        return "", [], best_score

    selected = [chunks[i] for i in top_indices]

    # Build source descriptions: PDF filename + (optional) title and author(s)
    by_source: Dict[str, Dict[str, str]] = {}
    for c in selected:
        src = c.get("source", "")
        if not src:
            continue
        if src not in by_source:
            by_source[src] = {
                "title": c.get("title", "") or "",
                "authors": c.get("authors", "") or "",
            }
    sources: List[str] = []
    for src, meta in by_source.items():
        desc = src
        if meta.get("title"):
            desc += f" — {meta['title']}"
        if meta.get("authors"):
            desc += f" (author(s): {meta['authors']})"
        sources.append(desc)

    context_parts = []
    for item in selected:
        src = item.get("source", "")
        title = item.get("title", "")
        authors = item.get("authors", "")
        header = src
        if title:
            header += f" — {title}"
        if authors:
            header += f" (author(s): {authors})"
        context_parts.append(f"[Source: {header}]\n{item['text']}")
    context = "\n\n".join(context_parts)
    return context, sources, best_score


def extract_docx_text(file_bytes: bytes) -> str:
    if Document is None:
        raise RuntimeError("python-docx is not installed. Run: python -m pip install python-docx")
    from io import BytesIO

    doc = Document(BytesIO(file_bytes))
    paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    return "\n".join(paragraphs)


def extract_upload_text(upload) -> str:
    if upload is None:
        return ""
    raw = upload.getvalue()
    name = upload.name or ""
    if name.lower().endswith(".pdf"):
        import tempfile

        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp.write(raw)
            tmp.flush()
            try:
                return extract_pdf_text(tmp.name)
            finally:
                try:
                    os.unlink(tmp.name)
                except Exception:
                    pass
    if name.lower().endswith(".docx"):
        return extract_docx_text(raw)
    return ""
