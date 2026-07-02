import os
from typing import List

import streamlit as st
from PIL import Image

from backend.core import (
    DEFAULT_HIERARCHY_XLSX,
    EMBEDDING_MODEL,
    LLM_MODEL,
    PDF_ROOTS,
    _normalize_dir,
    build_rag_index,
    call_llm,
    check_model_connections,
    extract_docx_text,
    extract_upload_text,
    retrieve_context,
)
from backend.knowledge_claims_service import (
    build_toulmin_excel,
    build_toulmin_json,
    extract_concepts_from_document,
    get_excel_extension,
    run_cimo_structuring,
    run_cimo_toulmin_analysis,
    run_semantic_network_builder,
)


def run_app() -> None:
    st.set_page_config(page_title="Cognitia", page_icon="CG", layout="centered")
    st.markdown(
        """
        <style>
            :root {
                --bg: #f6f8fb;
                --surface: #ffffff;
                --surface-2: #eef1f6;
                --text: #1f2933;
                --muted: #5b6573;
                --accent: #2563eb;
                --border: #d7dce4;
            }
            .stApp {
                background-color: var(--bg);
                color: var(--text);
            }
            .block-container {
                background-color: var(--bg);
                color: var(--text);
                padding-top: 2rem;
            }
            section[data-testid="stSidebar"] {
                background-color: var(--surface-2);
                border-right: 1px solid var(--border);
            }
            .header-wrap {
                display: flex;
                align-items: center;
                gap: 1rem;
                padding: 0.75rem 1rem;
                background: linear-gradient(135deg, #eef2ff 0%, #f8fafc 100%);
                border: 1px solid var(--border);
                border-radius: 14px;
                box-shadow: 0 4px 14px rgba(15,23,42,0.08);
            }
            .header-title {
                font-size: 1.6rem;
                font-weight: 700;
                letter-spacing: 0.2px;
                color: var(--text);
            }
            .header-subtitle {
                font-size: 0.95rem;
                color: var(--muted);
                margin-top: 0.1rem;
            }
            .card {
                background: var(--surface);
                border: 1px solid var(--border);
                border-radius: 12px;
                padding: 1rem 1.25rem;
                box-shadow: 0 4px 14px rgba(15,23,42,0.06);
            }
            .stChatMessage {
                background: var(--surface);
                border: 1px solid var(--border);
                border-radius: 12px;
                padding: 0.3rem 0.8rem;
            }
            .stTextInput>div>div>input {
                background: var(--surface);
                color: var(--text);
                border: 1px solid var(--border);
            }
        </style>
        """,
        unsafe_allow_html=True,
    )
    logo_filename = "ChatGPT Image Mar 11, 2026, 10_45_55 AM.png"
    app_dir = os.path.dirname(__file__)
    candidate_logo_paths = [
        os.path.join(app_dir, logo_filename),
        os.path.join(os.path.dirname(app_dir), logo_filename),
        os.path.join(os.path.dirname(os.path.dirname(app_dir)), logo_filename),
    ]
    logo_path = next((p for p in candidate_logo_paths if os.path.isfile(p)), "")
    if logo_path:
        try:
            logo_image = Image.open(logo_path)
        except Exception:
            logo_image = None
    else:
        logo_image = None

    st.markdown('<div class="header-wrap">', unsafe_allow_html=True)
    if logo_image is not None:
        st.image(logo_image, width=260)
    st.markdown(
        """
        <div>
            <div class="header-subtitle">Scientific Knowledge Hub</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.markdown("</div>", unsafe_allow_html=True)

    if "messages" not in st.session_state:
        st.session_state.messages = []

    llm_connected, llm_status_message, embedding_connected, embedding_status_message = check_model_connections()
    if not llm_connected:
        st.error(
            "Cannot connect to the LLM right now. "
            "Please make sure Ollama is running and required models are installed."
        )
        st.caption(llm_status_message)
    if not embedding_connected:
        st.error(
            "Cannot connect to the embedding model right now. "
            "Please make sure Ollama is running and required models are installed."
        )
        st.caption(embedding_status_message)

    with st.sidebar:
        st.subheader("Documents")
        default_root = PDF_ROOTS[0]
        selected_root = st.text_input("Documents folder", value=default_root)
        selected_root = _normalize_dir(selected_root) if selected_root.strip() else _normalize_dir(default_root)
        st.caption(f"Folder exists: {os.path.isdir(selected_root)}")
        force_reindex = st.button("Refresh index")
        min_score = st.slider("Relevance threshold", 0.0, 0.5, 0.15, 0.01)
        mode = st.radio(
            "Mode",
            ["Chat", "Document review", "Knowledge claims"],
            index=0,
        )

    cache_key = f"rag::{selected_root}"
    if "rag_cache" not in st.session_state:
        st.session_state.rag_cache = {}

    if force_reindex:
        st.session_state.rag_cache.pop(cache_key, None)

    if cache_key not in st.session_state.rag_cache:
        with st.spinner("Loading and indexing documents..."):
            st.session_state.rag_cache[cache_key] = build_rag_index([selected_root])

    rag_chunks, rag_embeddings, rag_norms = st.session_state.rag_cache[cache_key]

    with st.sidebar:
        st.write(f"Chunks: {len(rag_chunks)}")
        if not rag_chunks:
            st.warning("No PDF files found in the selected folder.")
        st.markdown('<div class="card">', unsafe_allow_html=True)
        st.caption("Models")
        st.write(f"LLM: {LLM_MODEL}")
        st.write(f"Embeddings: {EMBEDDING_MODEL}")
        if llm_connected:
            st.success("LLM status: connected")
        else:
            st.error("LLM status: not connected")
            st.caption(llm_status_message)
        if embedding_connected:
            st.success("Embedding status: connected")
        else:
            st.error("Embedding status: not connected")
            st.caption(embedding_status_message)
        st.markdown("</div>", unsafe_allow_html=True)

    if mode == "Chat":
        for message in st.session_state.messages:
            with st.chat_message(message["role"]):
                st.markdown(message["content"])

        user_input = st.chat_input("Type your message...")
        if user_input:
            st.session_state.messages.append({"role": "user", "content": user_input})
            with st.chat_message("user"):
                st.markdown(user_input)

            context, sources, score = retrieve_context(
                user_input, rag_chunks, rag_embeddings, rag_norms, min_score=min_score
            )

            if not context:
                assistant_reply = (
                    "I cannot assess this based on the available documents."
                )
            else:
                system_prompt = (
                    "You are Cognitia, a helpful chatbot for technical business administration. "
                    "Communicate only in English. Use only the provided context. "
                    "If the context is insufficient to answer, explicitly say: "
                    "'I cannot assess this based on the available documents.'"
                )
                messages = [
                    {"role": "system", "content": system_prompt},
                    {"role": "system", "content": f"Context:\n{context}"},
                ]
                history = st.session_state.messages[-6:]
                messages.extend(history)

                try:
                    assistant_reply = call_llm(messages)
                except Exception as exc:
                    assistant_reply = f"Something went wrong with the LLM request: {exc}"

                if sources:
                    sources_text = "\n".join([f"- {source}" for source in sources])
                    assistant_reply = f"{assistant_reply}\n\nSources (PDF files with title and author(s)):\n{sources_text}"

            st.session_state.messages.append({"role": "assistant", "content": assistant_reply})
            with st.chat_message("assistant"):
                st.markdown(assistant_reply)

    if mode == "Document review":
        st.subheader("Review a student document (Word)")
        st.caption("Upload a .docx file and click Generate review.")
        uploaded = st.file_uploader("Upload .docx", type=["docx"])
        generate = st.button("Generate review", type="primary", disabled=uploaded is None)

        if uploaded is not None:
            try:
                doc_text = extract_docx_text(uploaded.getvalue())
            except Exception as exc:
                st.error(str(exc))
                doc_text = ""

            if not doc_text:
                st.warning("No text extracted from the document.")
            else:
                preview = doc_text[:1200]
                with st.expander("Preview extracted text"):
                    st.write(preview + ("..." if len(doc_text) > 1200 else ""))

                if generate:
                    with st.spinner("Generating review..."):
                        context, sources, score = retrieve_context(
                            doc_text[:2000], rag_chunks, rag_embeddings, rag_norms, min_score=min_score
                        )

                        if not context:
                            st.warning("I cannot assess this based on the available documents.")
                        else:
                            review_prompt = (
                                "You are Cognitia, a strict but constructive reviewer. "
                                "Communicate only in English. Review the student's document using only the provided context. "
                                "Give: (1) a short summary, (2) key issues or gaps, "
                                "(3) specific improvement suggestions, and (4) a brief score out of 10. "
                                "If the context is insufficient, explicitly say: "
                                "'I cannot assess this based on the available documents.'"
                            )
                            messages = [
                                {"role": "system", "content": review_prompt},
                                {"role": "system", "content": f"Context:\n{context}"},
                                {"role": "user", "content": doc_text},
                            ]
                            try:
                                review_response = call_llm(messages)
                            except Exception as exc:
                                review_response = f"Something went wrong with the LLM request: {exc}"

                            st.markdown(review_response)
                            if sources:
                                st.markdown("**Sources (PDF files with title and author(s))**")
                                st.write("\n".join([f"- {source}" for source in sources]))

    if mode == "Knowledge claims":
        st.subheader("Knowledge claims")
        st.caption(
            "Four-phase flow: (1) Aristoteles → semantic network, (2) Denyer → **generates CIMO conjectures**, "
            "(3) Toulmin-Weaver → analyses CIMO + knowledge levels, (4) Knowledge-Base Generator (later). "
            "You can generate CIMO with Denyer first, then feed it to Toulmin."
        )
        kc_tool = st.radio(
            "Choose a tool",
            [
                "Semantic network (Aristoteles)",
                "CIMO structuring (Denyer)",
                "CIMO analysis (Toulmin)",
            ],
            horizontal=True,
        )

        if kc_tool == "CIMO analysis (Toulmin)":
            st.markdown("**Analyse and qualify CIMO conjectures (Phase 3)**")
            st.caption(
                "Input: document with CIMO conjectures (upload or use generated CIMO from Denyer below). "
                "Optional: document(s) with data or evidence for support."
            )
            use_denyer_output = (
                st.checkbox(
                    "Use generated CIMO conjectures from Denyer (Phase 2) as input",
                    value=bool(st.session_state.get("denyer_generated_cimo")),
                    key="toulmin_use_denyer",
                )
                and st.session_state.get("denyer_generated_cimo")
            )
            if use_denyer_output and st.session_state.get("denyer_generated_cimo"):
                with st.expander("View generated CIMO conjectures (from Denyer)"):
                    preview = st.session_state["denyer_generated_cimo"]
                    st.text(preview[:4000] + ("…" if len(preview) > 4000 else ""))
                    if len(preview) > 4000:
                        st.caption("(first 4000 characters; full text is used for analysis)")
            doc_upload = st.file_uploader(
                "Document with CIMO conjectures (PDF or Word)",
                type=["pdf", "docx"],
                key="toulmin_doc",
            )
            evidence_uploads = st.file_uploader(
                "Optional: document(s) with data/evidence (PDF or Word)",
                type=["pdf", "docx"],
                accept_multiple_files=True,
                key="toulmin_evidence",
            )
            hierarchy_upload = st.file_uploader(
                "Optional: knowledge-claims hierarchy (Excel .xlsx) – for more accurate knowledge level",
                type=["xlsx"],
                key="toulmin_hierarchy",
            )
            if os.path.isfile(DEFAULT_HIERARCHY_XLSX):
                st.caption("Default hierarchy from Knowledge claims folder will be used: 2025 11 13 kennisclaims_hierarchie.xlsx")
            else:
                st.caption("Without a hierarchy file, the built-in 10-level hierarchy (PDF table) is used. Place an .xlsx in the Knowledge claims folder to use it.")
            use_wisdom = st.checkbox(
                "Also determine certainty level using knowledge from Cognitia (document base)",
                value=True,
                key="toulmin_use_wisdom",
            )
            st.caption("When checked, relevant literature from the selected documents folder is included to support the knowledge level.")
            run_toulmin = st.button("Start CIMO and Toulmin analysis", type="primary")

            if run_toulmin and (doc_upload or use_denyer_output):
                conjectures_text = (
                    (st.session_state.get("denyer_generated_cimo") or "").strip()
                    if use_denyer_output
                    else extract_upload_text(doc_upload)
                )
                if not conjectures_text.strip():
                    st.warning("No text extracted from the document.")
                else:
                    evidence_texts = []
                    for up in evidence_uploads or []:
                        t = extract_upload_text(up)
                        if t.strip():
                            evidence_texts.append(t[:8000])
                    conjectures_trimmed = conjectures_text[:15000]
                    hierarchy_bytes = hierarchy_upload.getvalue() if hierarchy_upload else None
                    hierarchy_path = None
                    if not hierarchy_bytes and os.path.isfile(DEFAULT_HIERARCHY_XLSX):
                        hierarchy_path = DEFAULT_HIERARCHY_XLSX

                    wisdom_context = ""
                    wisdom_sources: List[str] = []
                    if use_wisdom and rag_chunks and rag_embeddings.size > 0:
                        with st.spinner("Searching Cognitia documents..."):
                            wisdom_context, wisdom_sources, _ = retrieve_context(
                                conjectures_trimmed[:3000],
                                rag_chunks,
                                rag_embeddings,
                                rag_norms,
                                top_k=6,
                                min_score=min_score,
                            )
                        if wisdom_sources:
                            st.caption(f"Cognitia: {len(wisdom_sources)} source(s) (PDF + title + author(s)) included for certainty level:")
                            st.write("\n".join([f"- {src}" for src in wisdom_sources]))

                    with st.spinner("Running CIMO and Toulmin analysis..."):
                        try:
                            result = run_cimo_toulmin_analysis(
                                conjectures_trimmed,
                                evidence_texts if evidence_texts else None,
                                call_llm=lambda msgs, **kw: call_llm(msgs, **kw),
                                hierarchy_xlsx_bytes=hierarchy_bytes,
                                hierarchy_xlsx_path=hierarchy_path,
                                wisdom_context=wisdom_context if wisdom_context else None,
                            )
                        except Exception as exc:
                            result = f"Something went wrong: {exc}"
                    st.markdown(result)
                    st.session_state["toulmin_last_result"] = result
            if st.session_state.get("toulmin_last_result"):
                st.markdown("---")
                st.caption("Export (technical spec: Excel and/or JSON)")
                excel_bytes = build_toulmin_excel(st.session_state["toulmin_last_result"])
                ext = get_excel_extension()
                st.download_button(
                    f"Download as {ext}",
                    data=excel_bytes,
                    file_name=f"cimo_toulmin_analyse{ext}",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" if ext == ".xlsx" else "text/csv",
                    key="dl_excel_toulmin",
                )
                json_str = build_toulmin_json(st.session_state["toulmin_last_result"])
                st.download_button(
                    "Download as JSON (evidence_matrix)",
                    data=json_str,
                    file_name="cimo_toulmin_evidence_matrix.json",
                    mime="application/json",
                    key="dl_json_toulmin",
                )

        elif kc_tool == "CIMO structuring (Denyer)":
            st.markdown("**Phase 2: Generate CIMO conjectures (Denyer)**")
            st.caption(
                "**Input for CIMO structuring:** a semantic network — i.e. a domain description with concepts, "
                "relations and influences. Source: (1) output from Aristoteles (Phase 1), (2) your own text, or (3) an uploaded PDF/Word. "
                "Denyer generates CIMO rows and conjectures from it. You can then feed them to Toulmin (Phase 3)."
            )
            use_aristoteles_output = (
                st.checkbox(
                    "Use semantic network from Aristoteles (Phase 1) as input",
                    value=bool(st.session_state.get("aristoteles_semantic_network")),
                    key="denyer_use_aristoteles",
                )
                and st.session_state.get("aristoteles_semantic_network")
            )
            if use_aristoteles_output and st.session_state.get("aristoteles_semantic_network"):
                denyer_input = st.session_state["aristoteles_semantic_network"]
                with st.expander("View semantic network used (from Aristoteles)"):
                    preview = denyer_input[:3000] + ("…" if len(denyer_input) > 3000 else "")
                    st.text(preview)
            else:
                denyer_input = st.text_area(
                    "Semantic network (text)",
                    height=200,
                    placeholder="Paste the semantic network text here (e.g. output from Aristoteles, or your own domain description with concepts and relations)...",
                    key="denyer_text",
                )
                denyer_file = st.file_uploader(
                    "Or upload a file (PDF/Word) with domain description or semantic network",
                    type=["pdf", "docx"],
                    key="denyer_upload",
                )
                if denyer_file:
                    denyer_input = extract_upload_text(denyer_file) or denyer_input
            run_denyer = st.button("Start CIMO structuring", type="primary")
            if run_denyer and (denyer_input or "").strip():
                with st.spinner("Generating CIMO conjectures..."):
                    try:
                        denyer_result = run_cimo_structuring(
                            (denyer_input or "")[:20000],
                            call_llm=lambda msgs, **kw: call_llm(msgs, **kw),
                        )
                    except Exception as exc:
                        denyer_result = f"Something went wrong: {exc}"
                st.markdown(denyer_result)
                st.session_state["denyer_generated_cimo"] = denyer_result
                st.success("CIMO conjectures generated. Go to **CIMO analysis (Toulmin)** and check 'Use generated CIMO conjectures from Denyer' to analyse them.")
            elif run_denyer:
                st.warning("Enter text or upload a file first.")

        else:
            st.markdown("**Semantic network around a central concept (Aristoteles)**")
            st.caption(
                "Choose manual input or upload a Word/PDF: the tool will extract central and related concepts from the document and build the semantic network (expansion to 25 concepts, definitions, relations, hierarchy)."
            )
            arist_input_mode = st.radio(
                "Enter concepts",
                ["Manual: fill in the fields below", "From document: upload Word or PDF"],
                key="arist_input_mode",
                horizontal=True,
            )

            central = ""
            related_list = []
            doc_text_arist = ""

            if arist_input_mode == "From document: upload Word or PDF":
                arist_upload = st.file_uploader(
                    "Upload Word (.docx) or PDF",
                    type=["docx", "pdf"],
                    key="arist_doc_upload",
                )
                if arist_upload is not None:
                    with st.spinner("Reading document..."):
                        doc_text_arist = extract_upload_text(arist_upload)
                    if not (doc_text_arist or "").strip():
                        st.warning("No text extracted from the document. Try another file.")
                    else:
                        st.session_state["arist_uploaded_doc_text"] = doc_text_arist
                        with st.expander("Preview document text"):
                            st.text(doc_text_arist[:2000] + ("..." if len(doc_text_arist) > 2000 else ""))
            else:
                central = (st.text_input("Central concept", placeholder="e.g. Sustainable business", key="arist_central") or "").strip()
                related_raw = st.text_input(
                    "Related concepts (max 10, comma-separated)",
                    placeholder="e.g. circular economy, CSR, supply chain management",
                    key="arist_related",
                )
                related_list = [x.strip() for x in (related_raw or "").split(",") if x.strip()][:10]

            run_arist = st.button("Generate semantic network", type="primary")

            if run_arist:
                if arist_input_mode == "From document: upload Word or PDF":
                    # Use session state so we still have the document after button click (uploader resets on rerun)
                    doc_to_use = (doc_text_arist or "").strip() or (st.session_state.get("arist_uploaded_doc_text") or "")
                    if not doc_to_use:
                        st.warning("Upload a Word or PDF document first, or the document could not be read.")
                    else:
                        with st.spinner("Extracting concepts from document..."):
                            try:
                                central, related_list = extract_concepts_from_document(
                                    doc_to_use,
                                    call_llm=lambda msgs, **kw: call_llm(msgs, **kw),
                                )
                            except Exception as exc:
                                st.error(f"Concept extraction failed: {exc}")
                                central, related_list = "", []
                        if central or related_list:
                            st.info(f"Found: **central** = {central or '(none)'}, **related** = {', '.join(related_list) or '(none)'}. Building semantic network.")
                        if (central or "").strip() or related_list:
                            with st.spinner("Building semantic network..."):
                                try:
                                    if not (central or "").strip() and related_list:
                                        central = related_list[0]
                                        related_list = related_list[1:10]
                                    arist_result = run_semantic_network_builder(
                                        (central or "").strip() or "Main concept",
                                        related_list,
                                        call_llm=lambda msgs, **kw: call_llm(msgs, **kw),
                                    )
                                except Exception as exc:
                                    arist_result = f"Something went wrong: {exc}"
                            st.markdown(arist_result)
                            st.session_state["aristoteles_semantic_network"] = arist_result
                            st.success("Semantic network generated. Go to **CIMO structuring (Denyer)** and check 'Use semantic network from Aristoteles' to generate CIMO conjectures.")
                        elif not (central or related_list):
                            st.warning("No concepts extracted from the document. Try another document or manual input.")
                else:
                    if not (central or "").strip():
                        st.warning("Enter at least the central concept.")
                    else:
                        with st.spinner("Building semantic network..."):
                            try:
                                arist_result = run_semantic_network_builder(
                                    central,
                                    related_list,
                                    call_llm=lambda msgs, **kw: call_llm(msgs, **kw),
                                )
                            except Exception as exc:
                                arist_result = f"Something went wrong: {exc}"
                        st.markdown(arist_result)
                        st.session_state["aristoteles_semantic_network"] = arist_result
                        st.success("Semantic network generated. Go to **CIMO structuring (Denyer)** and check 'Use semantic network from Aristoteles' to generate CIMO conjectures.")




if __name__ == "__main__":
    run_app()
