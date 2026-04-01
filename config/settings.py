from __future__ import annotations

import json

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _parse_str_list(v) -> list:
    """Accept plain comma-separated string, JSON array, or existing list."""
    if isinstance(v, list):
        return v
    if not v:
        return []
    s = str(v).strip()
    if s.startswith("["):
        try:
            return json.loads(s)
        except Exception:
            pass
    return [x.strip() for x in s.split(",") if x.strip()]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        env_ignore_empty=True,
        # Prevent pydantic-settings from auto-JSON-decoding list fields;
        # our field_validators handle parsing instead.
        env_parse_none_str="null",
    )

    # ── AI Provider ───────────────────────────────────────
    # Options: "anthropic", "openai", "gemini"
    ai_provider: str = "anthropic"

    # ── Anthropic ──────────────────────────────────────────
    anthropic_api_key: str = ""

    # ── OpenAI ────────────────────────────────────────────
    openai_api_key: str = ""

    # ── Google Gemini ─────────────────────────────────────
    gemini_api_key: str = ""

    # ── Groq (free tier) ──────────────────────────────────
    groq_api_key: str = ""

    # ── Telegram ──────────────────────────────────────────
    telegram_bot_token: str
    telegram_monitored_chat_ids: list[int] = []
    # MTProto user credentials — get from https://my.telegram.org → App configuration
    telegram_api_id: int = 0
    telegram_api_hash: str = ""
    telegram_session_path: str = "storage/telegram_user.session"

    @field_validator("telegram_monitored_chat_ids", mode="before")
    @classmethod
    def parse_chat_ids(cls, v):
        if isinstance(v, (str, int)):
            return [int(x.strip()) for x in str(v).split(",") if x.strip()]
        return v or []

    # ── Jira ──────────────────────────────────────────────
    jira_server_url: str = ""
    jira_username: str = ""
    jira_api_token: str = ""
    jira_project_keys: list[str] = []

    @field_validator("jira_project_keys", mode="before")
    @classmethod
    def parse_project_keys(cls, v):
        return _parse_str_list(v)

    # ── Google Docs ───────────────────────────────────────
    google_credentials_file: str = "credentials.json"
    google_token_file: str = "storage/token.json"
    google_doc_ids: list[str] = []

    @field_validator("google_doc_ids", mode="before")
    @classmethod
    def parse_doc_ids(cls, v):
        return _parse_str_list(v)

    # ── Project ───────────────────────────────────────────
    project_name: str = "My Project"

    # ── Storage ───────────────────────────────────────────
    chroma_persist_dir: str = "storage/chroma"
    sqlite_db_path: str = "storage/brain.db"

    # ── Brain ─────────────────────────────────────────────
    # Model name depends on provider:
    #   anthropic → claude-sonnet-4-6
    #   openai    → gpt-4o or gpt-4o-mini
    #   gemini    → gemini/gemini-2.0-flash or gemini/gemini-1.5-pro
    #   groq      → groq/qwen/qwen3-32b  or  groq/llama-3.1-8b-instant (free)
    brain_model: str = "groq/qwen/qwen3-32b"
    conversation_history_turns: int = 20
    rag_results_per_source: int = 5

    # ── Search & RAG ──────────────────────────────────────────────────
    search_limit: int = 10
    content_max_chars: int = 1500
    max_tokens: int = 4096
    max_tool_iterations: int = 8
    reranker_enabled: bool = True
    query_expansion_enabled: bool = True

    # ── Embeddings ────────────────────────────────────────────────────
    # "local" = all-MiniLM-L6-v2 (no cost), "openai" = text-embedding-3-small
    embedding_provider: str = "local"
    openai_embedding_model: str = "text-embedding-3-small"


_settings: Settings | None = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings
