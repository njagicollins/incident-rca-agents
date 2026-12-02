import pytest
from pydantic import ValidationError

from rca_agents.config import Settings


def make(**env) -> Settings:
    """Build Settings from only what the test passes in (ignore the real .env)."""
    return Settings(_env_file=None, **env)


def test_defaults_to_fake_mode_with_no_secrets():
    s = make()
    assert s.llm_mode == "fake"
    assert s.chat_reasoning_deployment == "gpt-4.1"


def test_foundry_mode_without_secrets_fails_fast():
    with pytest.raises(ValidationError, match="AZURE_OPENAI_ENDPOINT"):
        make(llm_mode="foundry")


def test_foundry_mode_with_secrets_loads():
    s = make(llm_mode="foundry", azure_openai_endpoint="https://x", azure_openai_api_key="k")
    assert s.azure_openai_api_key.get_secret_value() == "k"

def test_openai_mode_requires_key():
    with pytest.raises(ValidationError, match="OPENAI_API_KEY"):
        make(llm_mode="openai")


def test_secrets_are_hidden_when_printed():
    s = make(llm_mode="openai", openai_api_key="super-secret")
    assert "super-secret" not in repr(s)
    assert "super-secret" not in str(s.model_dump())


def test_unknown_mode_is_rejected():
    with pytest.raises(ValidationError):
        make(llm_mode="gemini")
