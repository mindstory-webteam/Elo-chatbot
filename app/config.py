"""Central configuration.

All settings are read from environment variables (or a local .env file).
Import the singleton ``settings`` anywhere in the app.
"""

from __future__ import annotations

from functools import lru_cache
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # LLM
    llm_provider: str = "anthropic"  # "anthropic" | "openai" | "deepseek"
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-sonnet-4-6"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    # DeepSeek is OpenAI-compatible: same wire format, different base_url.
    deepseek_api_key: str = ""
    deepseek_model: str = "deepseek-v4-flash"
    deepseek_base_url: str = "https://api.deepseek.com"

    # Embeddings
    embeddings_provider: str = "local"  # "local" | "openai"
    local_embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    openai_embedding_model: str = "text-embedding-3-small"

    # Storage
    chroma_dir: str = "./data/chroma"
    sqlite_path: str = "./data/sites.db"

    # Retrieval
    top_k: int = 5
    chunk_size: int = 350
    chunk_overlap: int = 60
    min_score: float = 0.0

    # Crawl
    max_pages: int = 100
    crawl_timeout: int = 15
    request_delay: float = 0.5
    user_agent: str = "WebsiteChatbot/1.0 (+https://example.com/bot)"

    # Server
    admin_token: str = "change-me"
    cors_origins: str = "*"

    @property
    def cors_origin_list(self) -> List[str]:
        if self.cors_origins.strip() == "*":
            return ["*"]
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
