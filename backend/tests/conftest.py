from pathlib import Path

import pytest

from app.criteria import load_criteria

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "data" / "examples"


@pytest.fixture(autouse=True)
def no_real_model_calls(monkeypatch):
    """Keep the suite offline: no global key means no external model calls."""
    monkeypatch.setenv("PRECHECK_MODEL_MODE", "global")
    monkeypatch.delenv("PRECHECK_MODEL_API_KEY", raising=False)
    monkeypatch.delenv("PRECHECK_GLOBAL_API_KEY", raising=False)


@pytest.fixture
def criteria_set():
    return load_criteria(EXAMPLES / "criteria-demo-01.json")


@pytest.fixture
def package_dir():
    return EXAMPLES / "DEMO-SET-01"


@pytest.fixture
def report(criteria_set, package_dir):
    from app.engine import build_report
    from app.documents import load_documents

    return build_report(criteria_set, load_documents(package_dir))
