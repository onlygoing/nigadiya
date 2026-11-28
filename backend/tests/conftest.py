from pathlib import Path

import pytest

from app.criteria import load_criteria

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "data" / "examples"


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
