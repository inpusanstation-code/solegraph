from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    postgres_user: str = "solegraph"
    postgres_password: str = "solegraph"
    postgres_db: str = "solegraph"
    postgres_host: str = "localhost"
    postgres_port: int = 5432

    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "solegraph-dev"

    ontology_path: str = ""  # empty = repo ontology/shoe_factory.yaml

    llm_provider: Literal["anthropic", "ollama"] = "anthropic"
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-sonnet-5-5"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen3:8b"

    # Document search (RAG). "hash" works offline with no model download;
    # "ollama" uses a real multilingual embedding model for better recall.
    embed_provider: Literal["hash", "ollama"] = "hash"
    ollama_embed_model: str = "bge-m3"
    knowledge_path: str = ""  # empty = repo knowledge/

    @property
    def postgres_dsn(self) -> str:
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
