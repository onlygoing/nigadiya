"""Ready-made system prompts for professional roles.

Assets are JSON files in ``resources/prompts``. A chosen asset or an edited
prompt is always combined with the mandatory verification rules, so a user
cannot accidentally disable source checks or ask the model for a verdict.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .model import SYSTEM_PROMPT

PROMPTS_DIR = Path(__file__).resolve().parent.parent / "resources" / "prompts"

MANDATORY_RULES = """\n\nОбязательные правила Http Services (не отменяются пользовательским промптом):
- Верни ТОЛЬКО JSON с полями findings, notes, gaps.
- Формат каждой записи findings: {"kind":"contradiction","what_is_wrong":"описание","why_it_matters":"причина","suggested_fix":"исправление","sources":[{"file_name":"имя файла с расширением","document_id":"точный идентификатор из заголовка страницы","page":1,"quote":"дословный фрагмент"}]}. Для расхождения укажи обе цитаты.
- При нескольких самостоятельных договорах сначала проверь каждый с его приложениями. Разные договоры и разные стороны могут иметь разные условия. Сверяй получателя платежей с поставщиком и основанием платежа. Для анализа связанности участников используй только признаки из документов и отмечай, какие сведения требуют подтверждения. Пиши кратко, по одному замечанию на отдельную проблему, с короткими дословными цитатами и точным document_id из метаданных. Не повторяй одну проблему разными словами.
- Сверяй условия и внутри одного файла, включая таблицы и приложения. Сопоставь итоговые суммы и включённый НДС для одного и того же объёма.
- Каждая цитата должна дословно присутствовать на указанной странице документа.
- Не выбирай «правильное» значение при расхождении: покажи оба с источниками.
- Сначала сравни значения между загруженными документами, затем с готовыми
  примерами; показывай все расхождения с источниками.
- Не выноси итоговых суждений о прохождении проверки по заявке.
- Не выдумывай страницы, документы, даты, реквизиты и ссылки на нормы.
"""


def _load_file(path: Path) -> dict[str, Any]:
    """Load and validate one prompt asset."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    for key in ("id", "label", "description", "system_prompt"):
        if key not in payload:
            raise ValueError(f"{path.name}: missing field {key}")
    return payload


def load_assets() -> list[dict[str, Any]]:
    """Return all ready-made prompt assets sorted by id."""
    if not PROMPTS_DIR.is_dir():
        return []
    assets = [_load_file(path) for path in sorted(PROMPTS_DIR.glob("*.json"))]
    return sorted(assets, key=lambda item: str(item["id"]))


def get_asset(asset_id: str | None) -> dict[str, Any] | None:
    """Return one asset by id, or None when the id is unknown."""
    if not asset_id:
        return None
    for asset in load_assets():
        if asset["id"] == asset_id:
            return asset
    return None


def resolve_system_prompt(
    asset_id: str | None = None,
    custom_prompt: str | None = None,
) -> dict[str, Any]:
    """Resolve the effective prompt and its origin for the response metadata."""
    asset = get_asset(asset_id)
    candidate = (custom_prompt or "").strip()
    if candidate:
        source = "custom"
        label = "Свой промпт"
    elif asset is not None:
        candidate = str(asset["system_prompt"]).strip()
        source = "asset"
        label = str(asset["label"])
    else:
        candidate = SYSTEM_PROMPT
        source = "default"
        label = "Стандартный промпт"
    return {
        "asset_id": asset["id"] if asset and source == "asset" else source,
        "label": label,
        "system_prompt": candidate + MANDATORY_RULES,
    }


def main() -> None:
    """List assets or print one full system prompt."""
    import argparse

    parser = argparse.ArgumentParser(description="System prompt assets")
    parser.add_argument("command", choices=["list", "show"])
    parser.add_argument("asset_id", nargs="?")
    args = parser.parse_args()
    if args.command == "list":
        for asset in load_assets():
            print(f"{asset['id']}: {asset['label']} — {asset['description']}")
        return
    if not args.asset_id:
        parser.error("show requires asset_id")
    asset = get_asset(args.asset_id)
    if asset is None:
        parser.error(f"unknown asset: {args.asset_id}")
    print(resolve_system_prompt(asset_id=args.asset_id)["system_prompt"])


if __name__ == "__main__":
    main()
