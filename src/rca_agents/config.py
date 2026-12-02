"""Central settings for the app.

Every setting is read once from environment variables (or the .env file),
checked, and handed out as one typed object. The rest of the code calls
get_settings() instead of reading os.environ directly.
"""

from functools import lru_cache
from typing import Literal

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Which "brain" the agents use. "fake" costs nothing and is used in tests.
    llm_mode: Literal["fake", "foundry", "openai"] = "fake"

    # Azure AI Foundry (main)
    azure_openai_endpoint: str | None = None
    azure_openai_api_key: SecretStr | None = None
    azure_openai_api_version: str = "2024-10-21"
    chat_fast_deployment: str = "gpt-4.1-mini"
    chat_reasoning_deployment: str = "gpt-4.1"
    embedding_deployment: str = "text-embedding-3-small"

    # OpenAI (backup)
    openai_api_key: SecretStr | None = None

    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    @model_validator(mode="after")
    def _check_required_secrets(self) -> "Settings":
        """Fail at startup, not mid-incident, if the chosen mode lacks its secrets."""
        if self.llm_mode == "foundry":
            missing = [
                name
                for name, value in [
                    ("AZURE_OPENAI_ENDPOINT", self.azure_openai_endpoint),
                    ("AZURE_OPENAI_API_KEY", self.azure_openai_api_key),
                ]
                if not value
            ]
            if missing:
                raise ValueError(f"LLM_MODE=foundry but missing: {', '.join(missing)}")
        if self.llm_mode == "openai" and not self.openai_api_key:
            raise ValueError("LLM_MODE=openai but missing: OPENAI_API_KEY")
        return self


@lru_cache
def get_settings() -> Settings:
    """Load settings once and reuse the same object everywhere."""
    return Settings()
