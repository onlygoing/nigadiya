"""Tests for prompt presets and their HTTP surface."""

from fastapi.testclient import TestClient

from app import prompt_assets
from app.main import app

EXPECTED_ROLES = {
    "procurement-officer",
    "lawyer",
    "technical-specialist",
    "editor",
    "user",
}


def _client() -> TestClient:
    return TestClient(app)


def _upload(name: str, text: str) -> tuple[str, tuple[str, bytes, str]]:
    return "files", (name, text.encode("utf-8"), "text/plain")


def test_load_assets_exposes_five_roles() -> None:
    assets = prompt_assets.load_assets()
    assert EXPECTED_ROLES.issubset({asset["id"] for asset in assets})
    for asset in assets:
        assert asset["label"]
        assert asset["description"]
        if asset["id"] != "user":
            assert asset["system_prompt"]


def test_user_role_starts_empty_and_keeps_rules() -> None:
    asset = prompt_assets.get_asset("user")
    assert asset is not None
    assert asset["system_prompt"] == ""

    resolved = prompt_assets.resolve_system_prompt(asset_id="user")
    assert resolved["asset_id"] == "user"
    assert "Пользовательская роль" in resolved["label"]
    assert (
        resolved["system_prompt"].strip()
        == prompt_assets.MANDATORY_RULES.strip()
    )


def test_get_asset_returns_none_for_unknown_id() -> None:
    assert prompt_assets.get_asset("no-such-role") is None


def test_resolve_prefers_custom_prompt_and_keeps_rules() -> None:
    resolved = prompt_assets.resolve_system_prompt(
        asset_id="lawyer",
        custom_prompt="Проверь только сроки.",
    )
    assert resolved["asset_id"] == "custom"
    assert "Проверь только сроки." in resolved["system_prompt"]
    assert prompt_assets.MANDATORY_RULES.strip() in resolved["system_prompt"]


def test_resolve_unknown_asset_uses_default_prompt() -> None:
    resolved = prompt_assets.resolve_system_prompt(asset_id="no-such-role")
    assert resolved["asset_id"] == "default"
    assert prompt_assets.MANDATORY_RULES.strip() in resolved["system_prompt"]


def test_api_lists_and_returns_prompt_assets() -> None:
    with _client() as client:
        listing = client.get("/api/prompts")
        assert listing.status_code == 200
        ids = {item["id"] for item in listing.json()}
        assert EXPECTED_ROLES.issubset(ids)

        asset = client.get("/api/prompts/lawyer")
        assert asset.status_code == 200
        assert asset.json()["id"] == "lawyer"

        missing = client.get("/api/prompts/no-such-role")
        assert missing.status_code == 404


def test_check_result_reports_selected_prompt() -> None:
    with _client() as client:
        created = client.post(
            "/api/checks",
            data={"prompt_asset_id": "editor"},
            files=[
                _upload("contract.txt", "=== PAGE 1 ===\nСрок: 30 дней."),
            ],
        )
        assert created.status_code == 200
        check_id = created.json()["check_id"]

        result = client.get(f"/api/checks/{check_id}")
        assert result.status_code == 200
        prompt = result.json()["prompt"]
        assert prompt["asset_id"] == "editor"
        assert "Редактор" in prompt["label"]
        assert prompt_assets.MANDATORY_RULES.strip() in prompt["system_prompt"]


def test_check_result_reports_edited_prompt() -> None:
    with _client() as client:
        created = client.post(
            "/api/checks",
            data={
                "prompt_asset_id": "editor",
                "system_prompt": "Проверь только сроки.",
            },
            files=[
                _upload("contract.txt", "=== PAGE 1 ===\nСрок: 30 дней."),
            ],
        )
        assert created.status_code == 200
        check_id = created.json()["check_id"]

        result = client.get(f"/api/checks/{check_id}")
        assert result.status_code == 200
        body = result.json()
        assert {"example_comparison", "prompt", "models", "privacy"}.issubset(body)
        prompt = body["prompt"]
        assert prompt["asset_id"] == "custom"
        assert "Проверь только сроки." in prompt["system_prompt"]
        assert prompt_assets.MANDATORY_RULES.strip() in prompt["system_prompt"]


def test_check_result_reports_empty_user_prompt() -> None:
    with _client() as client:
        created = client.post(
            "/api/checks",
            data={"prompt_asset_id": "user"},
            files=[
                _upload("contract.txt", "=== PAGE 1 ===\nСрок: 30 дней."),
            ],
        )
        assert created.status_code == 200
        result = client.get(f"/api/checks/{created.json()['check_id']}")
        assert result.status_code == 200
        prompt = result.json()["prompt"]
        assert prompt["asset_id"] == "user"
        assert prompt_assets.MANDATORY_RULES.strip() in prompt["system_prompt"]
        assert "Выбранный закон: 44-ФЗ" in prompt["system_prompt"]
