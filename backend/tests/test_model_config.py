import pytest

from app.model_config import (
    EndpointConfig,
    ModelConfig,
    PrivacyLevel,
    resolve_mode,
)


def test_defaults_are_hybrid_and_balanced(monkeypatch):
    for name in (
        "PRECHECK_MODEL_MODE",
        "PRECHECK_PRIVACY_LEVEL",
        "PRECHECK_LOCAL_BASE_URL",
        "PRECHECK_LOCAL_MODEL",
        "PRECHECK_MODEL_API_KEY",
        "PRECHECK_MODEL_BASE_URL",
        "PRECHECK_MODEL_NAME",
    ):
        monkeypatch.delenv(name, raising=False)
    config = ModelConfig.from_env()
    assert config.mode == "hybrid"
    assert config.privacy_level == PrivacyLevel.BALANCED
    assert config.local.base_url == "http://localhost:11434/v1"


def test_global_disabled_when_key_empty(monkeypatch):
    monkeypatch.delenv("PRECHECK_MODEL_API_KEY", raising=False)
    config = ModelConfig.from_env()
    assert config.global_endpoint is None


def test_global_api_key_alias_is_accepted(monkeypatch):
    monkeypatch.delenv("PRECHECK_MODEL_API_KEY", raising=False)
    monkeypatch.setenv("PRECHECK_GLOBAL_API_KEY", "alias-key")
    config = ModelConfig.from_env()
    assert config.global_endpoint is not None
    assert config.global_endpoint.api_key == "alias-key"


def test_resolve_mode_rejects_unknown():
    with pytest.raises(ValueError):
        resolve_mode("magic")
