"""Contract tests for the async check API and the finding format."""

from __future__ import annotations

import io

from fastapi.testclient import TestClient

CONTRACT = """--- page 1 ---
п. 3.1 Срок поставки: 10 рабочих дней с даты подписания.
Сумма договора 1 480 000,00 руб.
--- page 2 ---
п. 3.2 Сумма договора 1 500 000,00 руб.
"""

SPEC = """--- page 1 ---
п. 2.4 Срок поставки: 10 календарных дней с даты подписания.
Предмет: создание государственной информационной системы.
"""


def _client():
    from app.main import app

    return TestClient(app)


def _upload(name: str, text: str) -> tuple[str, tuple[str, bytes, str]]:
    return ("files", (name, text.encode("utf-8"), "text/plain"))


def test_post_creates_check_and_get_returns_result():
    client = _client()
    created = client.post(
        "/api/checks",
        files=[_upload("contract.txt", CONTRACT), _upload("spec.txt", SPEC)],
    )
    assert created.status_code == 200, created.text
    body = created.json()
    assert body["check_id"]
    assert body["status"] in {"completed", "failed"}

    fetched = client.get(f"/api/checks/{body['check_id']}")
    assert fetched.status_code == 200, fetched.text
    result = fetched.json()
    assert result["check_id"] == body["check_id"]
    assert "findings" in result
    assert "status" in result


def test_finding_has_four_fields_and_two_verified_source_quotes():
    from app.findings import analyze_documents, verify_quotes
    from app.documents import load_documents

    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "contract.txt").write_text(CONTRACT, encoding="utf-8")
        (root / "spec.txt").write_text(SPEC, encoding="utf-8")
        documents = load_documents(root)

    findings = verify_quotes(analyze_documents(documents), documents)
    assert findings, "expected a contradiction finding for the two terms"
    finding = findings[0].to_dict()
    for field in ("fragment", "what_is_wrong", "why_it_matters", "suggested_fix"):
        assert finding[field], f"missing field {field}"
    assert finding["kind"] == "contradiction"
    sources = finding["sources"]
    assert len(sources) == 2, "one quote from each of two documents"
    assert {s["file_name"] for s in sources} == {"contract.txt", "spec.txt"}
    for source in sources:
        assert source["verified"] is True
        assert source["quote"] in "".join(
            next(d for d in documents if d.document_id == source["document_id"]).pages
        )
        assert source["anchor"]


def test_fabricated_quote_is_not_accepted():
    from app.findings import Finding, FindingSource, verify_quotes
    from app.documents import load_documents

    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "contract.txt").write_text(CONTRACT, encoding="utf-8")
        documents = load_documents(root)

    finding = Finding(
        id="F-TEST",
        kind="contradiction",
        fragment="10 рабочих дней / 10 календарных дней",
        what_is_wrong="different terms",
        why_it_matters="the stage end date changes",
        suggested_fix="unify the term",
        sources=[
            FindingSource(
                file_name="contract.txt",
                document_id="contract",
                document_type="contract",
                page=1,
                quote="Цитата, которой нет в документе",
                anchor="п. 3.1",
            )
        ],
    )
    assert verify_quotes([finding], documents) == []


def test_unsupported_file_error_names_the_file():
    client = _client()
    created = client.post(
        "/api/checks", files=[_upload("malware.exe", "MZ")]
    )
    assert created.status_code == 200, created.text
    body = created.json()
    assert body["status"] == "failed"
    assert "malware.exe" in body["error"]


def test_result_distinguishes_demo_mode_and_empty_findings():
    client = _client()
    created = client.post(
        "/api/checks", files=[_upload("notes.txt", "Просто описание без чисел.")]
    )
    check_id = created.json()["check_id"]
    result = client.get(f"/api/checks/{check_id}").json()
    assert result["status"] == "completed"
    assert result["findings"] == []
    assert result["mode"] == "demo"
    assert result["model_called"] is False


def test_configured_model_response_is_used_when_available(monkeypatch):
    calls = []

    async def fake_analyze(self, system, user, **kwargs):
        calls.append(kwargs)
        from app.model_router import RouterResult

        return RouterResult(
            payload={
                "findings": [
                    {
                        "id": "F-MODEL",
                        "kind": "ambiguity",
                        "fragment": "Срок поставки: 10 рабочих дней",
                        "what_is_wrong": "term is ambiguous",
                        "why_it_matters": "deadline differs",
                        "suggested_fix": "specify calendar days",
                        "sources": [
                            {
                                "file_name": "contract.txt",
                                "document_id": "contract",
                                "document_type": "contract",
                                "page": 1,
                                "quote": "10 рабочих дней",
                                "anchor": "п. 3.1",
                            }
                        ],
                    }
                ],
                "notes": [],
                "gaps": [],
            },
            models=["global"],
            privacy={"redacted_count": 1},
            warnings=[],
        )

    monkeypatch.setattr("app.model_router.ModelRouter.analyze", fake_analyze)
    monkeypatch.setenv("PRECHECK_MODEL_MODE", "global")
    monkeypatch.setenv("PRECHECK_MODEL_API_KEY", "test-key")
    monkeypatch.setenv("PRECHECK_MODEL_NAME", "test-model")

    client = _client()
    created = client.post(
        "/api/checks", files=[_upload("contract.txt", CONTRACT), _upload("spec.txt", SPEC)]
    )
    result = client.get(f"/api/checks/{created.json()['check_id']}").json()
    assert calls, "model router must be called when configured"
    assert result["model_called"] is True
    assert result["mode"] == "global"
    assert result["models"] == ["global"]
    assert any(f["id"] == "F-MODEL" for f in result["findings"])


def test_check_response_includes_model_metadata(monkeypatch):
    from app import checks
    from app.model_router import RouterResult

    calls = []

    async def fake_analyze(self, system, user, **kwargs):
        calls.append(kwargs)
        return RouterResult(
            payload={"findings": [], "notes": [], "gaps": []},
            models=["local"],
            privacy={"redacted_count": 1},
            warnings=[],
        )

    monkeypatch.setattr("app.model_router.ModelRouter.analyze", fake_analyze)
    result = checks.create_check(
        [("contract.txt", b"page 1 text")],
        overrides={"mode": "local", "privacy_level": "off"},
    )
    assert result["status"] == "completed"
    assert result["mode"] == "local"
    assert result["models"] == ["local"]
    assert result["privacy"] == {"redacted_count": 1}


def test_explicit_model_check_fails_when_models_are_unreachable(monkeypatch):
    from app import checks
    from app.model_router import RouterResult

    async def fake_analyze(self, system, user, **kwargs):
        return RouterResult(
            payload={},
            models=[],
            privacy={},
            warnings=["Ни одна модель недоступна — демо-режим."],
        )

    monkeypatch.setattr("app.model_router.ModelRouter.analyze", fake_analyze)
    result = checks.create_check(
        [("contract.txt", b"page 1 text")],
        overrides={"mode": "hybrid"},
    )
    assert result["status"] == "failed"
    assert result["mode"] == "hybrid"
    assert "ИИ-проверка не выполнена" in result["error"]
    assert result["model_called"] is False
    assert result["models"] == []
    assert result["warnings"]


def test_models_status_endpoint(monkeypatch):
    from app.model_router import ModelRouter

    async def fake_status(self):
        return {"local": True, "global": False}

    monkeypatch.setattr(ModelRouter, "status", fake_status)
    response = _client().get("/api/models/status")
    assert response.status_code == 200
    from app.model_config import ModelConfig
    assert response.json() == {"local": True, "global": False, "local_model": ModelConfig.from_env().local.model}


def test_unknown_check_returns_readable_error():
    client = _client()
    response = client.get("/api/checks/does-not-exist")
    assert response.status_code == 404
    assert "not found" in response.json()["error"].lower()


def test_local_browser_origin_gets_cors_header():
    client = _client()
    response = client.get("/health", headers={"Origin": "http://127.0.0.1:8000"})
    assert response.headers.get("access-control-allow-origin")


def test_same_origin_health_endpoint():
    response = _client().get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_law_reaches_model_registry_and_saved_result(monkeypatch):
    from app.model_router import RouterResult

    prompts = []

    async def capture(self, system, user):
        prompts.append((system, user))
        return RouterResult(payload={}, models=["local"], privacy={}, warnings=[])

    monkeypatch.setattr("app.model_router.ModelRouter.analyze", capture)
    client = _client()
    for law, other in [("44-ФЗ", "223-ФЗ"), ("223-ФЗ", "44-ФЗ")]:
        data = {"system_prompt": "Сверь сроки"}
        if law == "223-ФЗ":
            data["procurement_law"] = law
        created = client.post("/api/checks", data=data, files=[_upload("contract.txt", CONTRACT)])
        result = client.get(f"/api/checks/{created.json()['check_id']}").json()
        assert result["procurement_law"] == law
        assert result["model_called"]
        system, user = prompts[-1]
        assert f"Выбранный закон: {law}" in system
        assert f'"code": "{law}"' in user
        assert f'"code": "{other}"' not in user
    invalid = client.post("/api/checks", data={"procurement_law": "other"}, files=[_upload("contract.txt", CONTRACT)])
    assert invalid.status_code == 422
