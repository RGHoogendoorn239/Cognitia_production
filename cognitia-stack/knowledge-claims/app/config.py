"""Service configuration, loaded from environment variables.

The input character caps were previously applied in the Streamlit UI layer of
the original app; they are relocated here so the API enforces them centrally.
"""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    # --- LLM gateway (OpenAI-compatible, e.g. LiteLLM / HR DataLab) ---
    # The gateway speaks the OpenAI API (/v1/...), NOT Ollama's /api/*.
    datalab_base_url: str = "http://100.104.254.98:4000/v1"  # DATALAB_BASE_URL
    datalab_api_key: str = ""  # DATALAB_API_KEY (required; never hardcode)
    llm_model: str = "qwen3.6-35b"  # LLM_MODEL
    embedding_model: str = "qwen3-embed-0.6b"  # EMBEDDING_MODEL (health check only)
    llm_timeout_s: float = 600.0  # long generations
    # qwen3.6-35b is a REASONING model: without a generous completion budget the
    # visible answer can come back empty while it "thinks" (trace in reasoning_content).
    llm_max_tokens: int = 8000  # LLM_MAX_TOKENS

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
