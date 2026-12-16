from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(ROOT_DIR / ".env", Path(".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "local"
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    log_level: str = "INFO"
    app_in_docker: bool = False

    database_url: str = Field(
        default="postgresql+asyncpg://incidentpilot:change_me@localhost:5432/incidentpilot"
    )
    database_url_sync: str = Field(
        default="postgresql+psycopg://incidentpilot:change_me@localhost:5432/incidentpilot"
    )

    ollama_base_url: str = "http://localhost:11434"
    ollama_chat_model: str = "qwen3:4b"
    ollama_embed_model: str = "embeddinggemma"

    phoenix_endpoint: str = "http://localhost:6006"
    phoenix_project_name: str = "incidentpilot"
    phoenix_enabled: bool = True

    def ollama_url_for_runtime(self) -> str:
        """Ollama runs on the Mac host; remap when the API is containerized."""
        if self.app_in_docker and "localhost" in self.ollama_base_url:
            return self.ollama_base_url.replace("localhost", "host.docker.internal")
        return self.ollama_base_url


@lru_cache
def get_settings() -> Settings:
    return Settings()
