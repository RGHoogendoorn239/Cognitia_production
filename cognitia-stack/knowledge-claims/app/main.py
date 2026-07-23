"""FastAPI application entrypoint for the Cognitia knowledge-claims service.

This service is the engine for Mode 3 (the CIMO / Toulmin knowledge-claims
workflow). It is stateless with respect to RAG — Open WebUI owns the document
library and vector store — and only persists analysis runs for history/export.
"""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.routers import analysis, cimo, concepts, exports, health, runs, semantic_network

app = FastAPI(
    title="Cognitia Knowledge-Claims Service",
    version="1.0.0",
    summary="Aristoteles → Denyer → Toulmin knowledge-claims pipeline over the DataLab LLM gateway.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for module in (health, semantic_network, concepts, cimo, analysis, exports, runs):
    app.include_router(module.router)
