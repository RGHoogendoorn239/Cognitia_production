"""Service configuration, loaded from environment variables.

The input character caps were previously applied in the Streamlit UI layer of
the original app; they are relocated here so the API enforces them centrally.
"""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    # --- Ollama / LLM ---
    ollama_base_url: str = "http://ollama:11434"  # OLLAMA_BASE_URL
    llm_model: str = "llama3"  # LLM_MODEL
    embedding_model: str = "nomic-embed-text"  # EMBEDDING_MODEL (health check only)
    llm_timeout_s: float = 600.0  # long generations
    llm_num_ctx: int | None = 8192  # llama3 context window

    # --- Database (service-owned, separate from Open WebUI's DB) ---
    kc_database_url: str = "sqlite:///./kc.db"  # KC_DATABASE_URL (postgres in Docker)

    # --- Input caps (relocated from the old Streamlit layer) ---
    cap_conjectures: int = 15000
    cap_denyer_input: int = 20000
    cap_evidence_each: int = 8000
    cap_wisdom_context: int = 12000

    # --- HTTP ---
    cors_origins: list[str] = ["*"]


settings = Settings()
