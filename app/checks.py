"""Check lifecycle: accept a package, analyse it, expose a readable result."""

from __future__ import annotations

import json
import os
import re
import tempfile
import threading
import uuid
from pathlib import Path
from typing import Any

from . import analogs as analogs_module
from . import model as model_module
from .documents import infer_document_type, split_pages, _read_text
from .findings import analyze_documents, verify_quotes
from .models import Document

SUPPORTED_SUFFIXES = (".txt", ".md", ".docx", ".xlsx", ".pdf")

_store: dict[str, dict[str, Any]] = {}
_lock = threading.Lock()


def _result(
    check_id: str,
    status: str,
    *,
    mode: str = "demo",
    model_called: bool = False,
    error: str | None = None,
    **extra: Any,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "check_id": check_id,
        "status": status,
        "mode": mode,
        "model_called": model_called,
        "findings": [],
        "documents": [],
        "warnings": [],
        "notes": [],
        "gaps": [],
        "error": error,
    }
    result.update(extra)
    with _lock:
        _store[check_id] = result
    return result


def get_check(check_id: str) -> dict[str, Any] | None:
    with _lock:
        result = _store.get(check_id)
    return dict(result) if result else None


class UnsupportedFileError(ValueError):
    pass


def _safe_error_message(error: BaseException) -> str:
    """Never echo an upstream credential in a check error, whatever its shape."""
    message = re.sub(r"Bearer\s+\S+", "Bearer ***", str(error))
    key = os.getenv("PRECHECK_MODEL_API_KEY", "").strip()
    if key:
        message = message.replace(key, "***")
    return message


def _read_package(
    files: list[tuple[str, bytes]], root: Path
) -> tuple[list[Document], dict[str, str], list[str]]:
    documents: list[Document] = []
    file_names: dict[str, str] = {}
    warnings: list[str] = []

    for name, content in files:
        safe_name = Path(name).name
        suffix = Path(safe_name).suffix.lower()
        if suffix not in SUPPORTED_SUFFIXES:
            raise UnsupportedFileError(safe_name)
        path = root / safe_name
        path.write_bytes(content)
        document_id = Path(safe_name).stem
        file_names[document_id] = safe_name
        try:
            pages = split_pages(_read_text(path))
        except Exception as error:
            warnings.append(f"Could not read {safe_name}: {error}")
            continue
        if not pages:
            warnings.append(f"Could not read {safe_name}: no text found")
            continue
        documents.append(
            Document(
                document_id=document_id,
                document_type=infer_document_type(safe_name),
                pages=pages,
            )
        )
    return documents, file_names, warnings


def _criteria_id(criteria_bytes: bytes | None) -> tuple[str | None, dict | None]:
    if not criteria_bytes:
        return None, None
    try:
        criteria = json.loads(criteria_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError(f"Invalid criteria JSON: {error}") from error
    if not isinstance(criteria, dict):
        raise ValueError("Criteria JSON must be an object")
    return criteria.get("criteria_set_id"), criteria


def create_check(
    files: list[tuple[str, bytes]], criteria_bytes: bytes | None = None
) -> dict[str, Any]:
    check_id = str(uuid.uuid4())
    try:
        if not files:
            raise ValueError("No files uploaded")
        criteria_id, criteria = _criteria_id(criteria_bytes)
        with tempfile.TemporaryDirectory() as tmp:
            documents, file_names, warnings = _read_package(files, Path(tmp))
        if not documents:
            raise ValueError("No readable documents in the package")

        config = model_module.ModelConfig.from_env()
        payload: dict[str, Any] | None = None
        mode = "demo"
        model_called = False
        if config is not None:
            system_prompt, user_prompt = model_module.build_prompt(documents, criteria)
            payload = model_module.call_model(config, system_prompt, user_prompt)
            mode = "model"
            model_called = True

        findings = analogs_module.attach_analogs(
            verify_quotes(
                analyze_documents(documents, file_names, payload), documents
            )
        )
        return _result(
            check_id,
            "completed",
            mode=mode,
            model_called=model_called,
            criteria_set_id=criteria_id,
            findings=[finding.to_dict() for finding in findings],
            documents=[
                {
                    "file_name": file_names[document.document_id],
                    "document_id": document.document_id,
                    "document_type": document.document_type,
                    "pages": len(document.pages),
                    "status": "read",
                }
                for document in documents
            ],
            warnings=warnings,
            notes=(payload or {}).get("notes", []),
            gaps=(payload or {}).get("gaps", []),
        )
    except UnsupportedFileError as error:
        name = str(error)
        return _result(
            check_id,
            "failed",
            error=(
                f"Unsupported file: {name}. "
                f"Supported formats: {', '.join(SUPPORTED_SUFFIXES)}"
            ),
        )
    except ValueError as error:
        return _result(check_id, "failed", error=_safe_error_message(error))
    except Exception as error:
        return _result(
            check_id, "failed", error=f"Check failed: {_safe_error_message(error)}"
        )
