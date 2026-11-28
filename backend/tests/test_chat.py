"""Tests for the local buyer-supplier chat."""

from fastapi.testclient import TestClient

from app import chat
from app.main import app


def _client() -> TestClient:
    return TestClient(app)


def test_text_message_roundtrip(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("PRECHECK_CHAT_DB_PATH", str(tmp_path / "chat.sqlite3"))
    message = chat.add_text("buyer", "Здравствуйте")
    assert message["sender_role"] == "buyer"
    assert message["kind"] == "text"
    assert chat.list_messages()[0]["text"] == "Здравствуйте"


def test_contract_metadata_and_path(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("PRECHECK_CHAT_DB_PATH", str(tmp_path / "chat.sqlite3"))
    message = chat.add_contract("supplier", "Проект", "contract.txt", b"amount 100")
    assert message["kind"] == "contract"
    assert message["file_name"] == "contract.txt"
    assert message["size"] == 10
    path = chat.contract_path(message["id"])
    assert path is not None
    assert path.read_bytes() == b"amount 100"


def test_unknown_role_is_rejected(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("PRECHECK_CHAT_DB_PATH", str(tmp_path / "chat.sqlite3"))
    try:
        chat.add_text("stranger", "привет")
    except ValueError:
        pass
    else:
        raise AssertionError("unknown role must be rejected")
    assert chat.list_messages() == []


def test_api_text_and_contract_roundtrip(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("PRECHECK_CHAT_DB_PATH", str(tmp_path / "chat.sqlite3"))
    with _client() as client:
        response = client.post(
            "/api/chat/text", json={"sender_role": "buyer", "text": "Привет"}
        )
        assert response.status_code == 200
        listing = client.get("/api/chat")
        assert listing.status_code == 200
        assert listing.json()[0]["text"] == "Привет"

        uploaded = client.post(
            "/api/chat/contract",
            data={"sender_role": "supplier", "text": "Проект договора"},
            files={
                "file": (
                    "contract.txt",
                    "Сумма 1000000 руб.".encode("utf-8"),
                    "text/plain",
                )
            },
        )
        assert uploaded.status_code == 200
        message_id = uploaded.json()["id"]
        downloaded = client.get(f"/api/chat/contract/{message_id}")
        assert downloaded.status_code == 200
        assert downloaded.content == "Сумма 1000000 руб.".encode("utf-8")


def test_api_download_unknown_message(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("PRECHECK_CHAT_DB_PATH", str(tmp_path / "chat.sqlite3"))
    with _client() as client:
        response = client.get("/api/chat/contract/no-such-message")
        assert response.status_code == 404
