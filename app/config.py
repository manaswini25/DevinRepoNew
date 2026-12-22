"""Application configuration via environment variables."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
POLICY_DIR = BASE_DIR / "app" / "policies"


class Settings(BaseSettings):
    """Runtime settings. LLM keys are optional; without them the system uses
    a deterministic offline extractor and hashing embeddings so the whole
    pipeline remains testable and explainable."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "FinTrust Fraud Investigation API"
    environment: str = "dev"

    # Demo-grade API keys -> role mapping (see app/auth.py). Override in env.
    api_key_customer: str = "demo-customer-key"
    api_key_analyst: str = "demo-analyst-key"
    api_key_service: str = "demo-service-key"

    # Optional LLM provider for GenAI extraction. If unset, a deterministic
    # offline extractor is used (recommended for tests and demos).
    llm_provider: str = "offline"  # "offline" | "openai" | "gemini"
    openai_api_key: str | None = None
    gemini_api_key: str | None = None
    llm_model: str = "gpt-4o-mini"

    # Persistence locations
    audit_log_path: str = str(DATA_DIR / "audit_log.jsonl")
    case_store_path: str = str(DATA_DIR / "cases.json")

    # RAG retrieval
    rag_top_k: int = 3
    rag_min_score: float = 0.15  # below this the policy agent abstains

    # Default orchestration runtime: "langgraph" | "adk"
    default_runtime: str = "langgraph"


@lru_cache
def get_settings() -> Settings:
    return Settings()
