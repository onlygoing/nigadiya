import pytest

from app.model_config import EndpointConfig, ModelConfig, PrivacyLevel
from app.model_router import ModelResponseError, ModelRouter, decide_flow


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
async def test_hybrid_sends_only_masked_text_to_global(monkeypatch):
    captured = []

    async def fake_call(endpoint, system, user):
        captured.append((endpoint.model, system, user))
        return {"findings": [{"fragment": "ИНН 7707083893"}], "notes": [], "gaps": []}

    monkeypatch.setattr("app.model_router.ModelRouter._call", staticmethod(fake_call))
    result = await ModelRouter(_config()).analyze(
        "system",
        "Клиент ИНН 7707083893, сумма 100000 руб.",
        local_ok=True,
        global_ok=True,
    )
    assert result.models == ["local", "global"]
    assert captured[0][2] == "Клиент ИНН 7707083893, сумма 100000 руб."
    assert "7707083893" not in captured[1][2]
    assert "7707083893" not in captured[1][1]
    assert "Findings локальной модели" in captured[1][1]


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


@pytest.mark.asyncio
async def test_invalid_json_raises_protocol_error(monkeypatch):
    class Response:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": [{"message": {"content": "not json"}}]}

    class Client:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, *args, **kwargs):
            return Response()

    monkeypatch.setattr("app.model_router.httpx.AsyncClient", lambda **kwargs: Client())
    with pytest.raises(ModelResponseError, match="некорректный JSON"):
        await ModelRouter._call(_config().local, "system", "user")


@pytest.mark.asyncio
async def test_analyze_does_not_hide_protocol_error(monkeypatch):
    async def bad_call(endpoint, system, user):
        raise ModelResponseError("модель вернула некорректный JSON")

    monkeypatch.setattr("app.model_router.ModelRouter._call", staticmethod(bad_call))
    with pytest.raises(ModelResponseError):
        await ModelRouter(_config("local")).analyze(
            "system", "user", local_ok=True, global_ok=False
        )


def test_check_fails_loudly_when_model_json_is_invalid(monkeypatch):
    from app.checks import create_check

    async def bad_analyze(self, system, user, **kwargs):
        error = ModelResponseError("модель вернула некорректный JSON")
        error.models = ["local"]
        raise error

    monkeypatch.setenv("PRECHECK_MODEL_MODE", "local")
    monkeypatch.setattr("app.model_router.ModelRouter.analyze", bad_analyze)
    result = create_check(
        [
            (
                "contract.txt",
                "--- page 1 ---\nСумма контракта 1000000 руб.".encode("utf-8"),
            )
        ]
    )
    assert result["status"] == "failed"
    assert result["mode"] == "local"
    assert result["model_called"] is True
    assert "некорректный JSON" in result["error"]
