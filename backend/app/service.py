"""Single entry point for a check run."""

from __future__ import annotations

from pathlib import Path

from .criteria import load_criteria
from .documents import load_documents
from .engine import build_report
from .models import CriteriaSet, Report


def run_check(criteria_path: str | Path, package_dir: str | Path) -> Report:
    criteria_set: CriteriaSet = load_criteria(criteria_path)
    documents = load_documents(package_dir)
    return build_report(criteria_set, documents)


def run_check_data(criteria_set: CriteriaSet, package_dir: str | Path) -> Report:
    return build_report(criteria_set, load_documents(package_dir))
