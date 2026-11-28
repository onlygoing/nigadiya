import pytest

from app.model_config import EndpointConfig, ModelConfig, PrivacyLevel
from app.model_router import ModelRouter, decide_flow


def _config(mode="hybrid") -> ModelConfig:
    return ModelConfig(
        mode=mode,
        privacy_level=PrivacyLevel.BALANCED,
        local=EndpointConfig("http://local/v1", "qwen"),
        global_endpoint=EndpointConfig("http://global/v1", "gpt", "key"),
    )


def test_hybrid_with_both_endpoints_uses_local_then_global():
    assert decide_flow(_config(), local_ok=True, global_ok=True) == ["local", "global"]


def test_hybrid_falls_back_to_reachable_endpoint():
    assert decide_flow(_config(), local_ok=False, global_ok=True) == ["global"]
    assert decide_flow(_config(), local_ok=True, global_ok=False) == ["local"]


def test_global_mode_never_calls_local():
    assert decide_flow(_config("global"), local_ok=True, global_ok=True) == ["global"]


@pytest.mark.asyncio
async def test_status_marks_unreachable(monkeypatch):
    router = ModelRouter(_config())

    async def fake_get(self, url, **kwargs):
        class Response:
            status_code = 200 if "local" in url else 500

        return Response()

    monkeypatch.setattr("httpx.AsyncClient.get", fake_get)
    status = await router.status()
    assert status["local"] is True
    assert status["global"] is False
