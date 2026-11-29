"""Check lifecycle: accept a package, analyse it, expose a readable result."""

from __future__ import annotations

import json
import re
import tempfile
import uuid
from pathlib import Path
from typing import Any

from . import analogs as analogs_module
from . import example_corpus, model as model_module
from . import prompt_assets, reference_db, storage
from .criteria import parse_criteria, parse_criteria_data
from .documents import SUPPORTED_SUFFIXES, infer_document_type, split_pages, _read_text
from .findings import analyze_documents, validate_regulations, verify_quotes
from .models import Document

REGISTRY_PATH = Path(__file__).resolve().parent.parent / "data" / "normative-registry.json"
DISCLAIMER = (
    "Результаты сгенерированы ИИ и носят информационный характер. "
    "Они не являются юридическим заключением и не заменяют проверку специалистом."
)


LAW_GUIDANCE = {
    "44-ФЗ": "Сопоставь описание объекта, извещение и условия проекта контракта: предмет, этап, количество, сроки, приёмку и оплату. Учитывай способ закупки и применимость требования. Различай НМЦК и цену заключённого контракта.",
    "223-ФЗ": "Сопоставь извещение, документацию и проект договора. Учитывай способ закупки и приложенное положение о закупке заказчика. Для вывода по положению цитируй его применимый пункт. Если текст положения недоступен, отметь ограничение. Не переноси требования контрактной системы автоматически.",
}


def _load_registry(procurement_law: str) -> dict[str, Any]:
    try:
        registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
        return {"entries": [entry for entry in registry["entries"] if entry["code"] == procurement_law]}
    except (OSError, json.JSONDecodeError):
        return {"entries": []}


def _result(
    check_id: str,
    status: str,
    *,
    mode: str = "demo",
    model_called: bool = False,
    error: str | None = None,
    pages: dict[str, Any] | None = None,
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
        "reference": None,
        "example_comparison": None,
        "criteria_set_id": None,
        "prompt": None,
        "models": [],
        "privacy": None,
        "disclaimer": DISCLAIMER,
        "error": error,
    }
    result.update(extra)
    storage.save_check(result, pages)
    return result


def get_check(check_id: str) -> dict[str, Any] | None:
    return storage.load_check(check_id)


class UnsupportedFileError(ValueError):
    pass


def _read_package(
    files: list[tuple[str, bytes]], root: Path
) -> tuple[list[Document], dict[str, str], list[str]]:
    documents: list[Document] = []
    file_names: dict[str, str] = {}
    warnings: list[str] = []
    used_ids: set[str] = set()

    for name, content in files:
        safe_name = Path(name).name
        suffix = Path(safe_name).suffix.lower()
        if suffix not in SUPPORTED_SUFFIXES:
            raise UnsupportedFileError(safe_name)
        path = root / safe_name
        path.write_bytes(content)
        base_id = Path(safe_name).stem
        document_id = base_id
        index = 2
        while document_id in used_ids:
            document_id = f"{base_id}-{suffix.lstrip('.')}-{index}"
            index += 1
        used_ids.add(document_id)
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
        criteria = parse_criteria_data(criteria_bytes.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError) as error:
        raise ValueError(f"Не удалось прочитать критерии: {error}") from error
    if not isinstance(criteria, dict):
        raise ValueError("Criteria JSON must be an object")
    return criteria.get("criteria_set_id"), criteria


def create_check(
    files: list[tuple[str, bytes]],
    criteria_bytes: bytes | None = None,
    overrides: dict | None = None,
    *,
    procurement_law: str = "44-ФЗ",
) -> dict[str, Any]:
    import asyncio

    from .model_config import ModelConfig
    from .model_router import ModelResponseError, ModelRouter

    check_id = str(uuid.uuid4())
    criteria_id: str | None = None
    prompt: dict | None = None
    models: list[str] = []
    privacy: dict[str, Any] | None = None
    warnings: list[str] = []
    mode = "demo"
    model_called = False
    try:
        if not files:
            raise ValueError("No files uploaded")
        criteria_id, criteria = _criteria_id(criteria_bytes)
        with tempfile.TemporaryDirectory() as tmp:
            documents, file_names, warnings = _read_package(files, Path(tmp))
        if not documents:
            raise ValueError("No readable documents in the package")

        registry = _load_registry(procurement_law)
        reference = None
        example_comparison = None
        parsed_criteria = None
        if criteria is not None:
            try:
                reference = reference_db.compare_check(criteria, documents)
            except Exception as error:
                message = re.sub(r"Bearer\s+\S+", "Bearer ***", str(error))
                warnings.append(f"Эталонная сверка недоступна: {message[:200]}")
            try:
                parsed_criteria = parse_criteria(criteria)
            except Exception as error:
                message = re.sub(r"Bearer\s+\S+", "Bearer ***", str(error))
                warnings.append(f"Критерии для сверки с примерами не прочитаны: {message[:200]}")
        if parsed_criteria is not None:
            try:
                example_comparison = example_corpus.compare_with_examples(
                    documents, parsed_criteria
                )
            except Exception as error:
                message = re.sub(r"Bearer\s+\S+", "Bearer ***", str(error))
                warnings.append(f"Сверка с примерами недоступна: {message[:200]}")
        config = ModelConfig.from_env().with_overrides(overrides)
        prompt = prompt_assets.resolve_system_prompt(
            asset_id=(overrides or {}).get("prompt_asset_id"),
            custom_prompt=(overrides or {}).get("system_prompt"),
        )
        prompt["system_prompt"] += f"\nВыбранный закон: {procurement_law}. {LAW_GUIDANCE[procurement_law]} Используй нормативные ссылки только из реестра выбранного закона. Сверяй применимость к дате и виду закупки.\n"
        payload: dict[str, Any] | None = None
        privacy = {"redacted_count": 0}
        try:
            system_prompt, user_prompt = model_module.build_prompt(
                documents, criteria, registry, prompt["system_prompt"]
            )
            router_result = asyncio.run(
                ModelRouter(config).analyze(system_prompt, user_prompt)
            )
            payload = router_result.payload or None
            models = router_result.models
            privacy = router_result.privacy
            warnings.extend(router_result.warnings)
            if models:
                mode = config.mode
                model_called = True
        except ModelResponseError:
            raise
        except Exception as error:
            message = re.sub(r"Bearer\s+\S+", "Bearer ***", str(error))
            warnings.append(f"Модель недоступна, демо-режим: {message[:200]}")

        explicit_ai_check = bool((overrides or {}).get("mode"))
        if explicit_ai_check and not model_called:
            return _result(
                check_id, "failed", mode=config.mode, procurement_law=procurement_law,
                error="ИИ-проверка не выполнена. " + " ".join(warnings),
                warnings=warnings, prompt=prompt, criteria_set_id=criteria_id,
            )

        analyzed = analyze_documents(documents, file_names, payload)
        checked, regulation_warnings = validate_regulations(analyzed, registry)
        warnings.extend(regulation_warnings)
        findings = analogs_module.attach_analogs(verify_quotes(checked, documents, file_names))
        pages = {
            document.document_id: {
                "file_name": file_names[document.document_id],
                "document_type": document.document_type,
                "pages": [
                    {"page": number, "text": text}
                    for number, text in enumerate(document.pages, start=1)
                ],
            }
            for document in documents
        }
        return _result(
            check_id,
            "completed",
            mode=mode,
            model_called=model_called,
            models=models,
            privacy=privacy,
            procurement_law=procurement_law,
            criteria_set_id=criteria_id,
            prompt=prompt,
            reference=reference,
            example_comparison=example_comparison,
            pages=pages,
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
    except ModelResponseError as error:
        message = re.sub(r"Bearer\s+\S+", "Bearer ***", str(error))
        called_models = getattr(error, "models", [])
        if called_models:
            models = called_models
            mode = config.mode
            model_called = True
        return _result(
            check_id,
            "failed",
            mode=mode,
            model_called=model_called,
            criteria_set_id=criteria_id,
            prompt=prompt,
            models=models,
            privacy=privacy,
            warnings=warnings,
            error=f"Модель вызвана, но вернула некорректный JSON: {message}",
        )
    except UnsupportedFileError as error:
        name = str(error)
        return _result(
            check_id,
            "failed",
            mode=mode,
            model_called=model_called,
            procurement_law=procurement_law,
            criteria_set_id=criteria_id,
            prompt=prompt,
            models=models,
            privacy=privacy,
            warnings=warnings,
            error=(
                f"Unsupported file: {name}. "
                f"Supported formats: {', '.join(SUPPORTED_SUFFIXES)}"
            ),
        )
    except ValueError as error:
        return _result(
            check_id,
            "failed",
            mode=mode,
            model_called=model_called,
            procurement_law=procurement_law,
            criteria_set_id=criteria_id,
            prompt=prompt,
            models=models,
            privacy=privacy,
            warnings=warnings,
            error=str(error),
        )
    except Exception as error:
        message = re.sub(r"Bearer\s+\S+", "Bearer ***", str(error))
        return _result(
            check_id,
            "failed",
            mode=mode,
            model_called=model_called,
            procurement_law=procurement_law,
            criteria_set_id=criteria_id,
            prompt=prompt,
            models=models,
            privacy=privacy,
            warnings=warnings,
            error=f"Check failed: {message}",
        )
