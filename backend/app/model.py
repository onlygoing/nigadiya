"""Model call path for document analysis.

The API key is read only from the environment. With no key the service runs in
an explicitly labelled demo mode and never pretends a model was called.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass

from .models import Document

SYSTEM_PROMPT = """Ты анализируешь комплект документов закупки по 44-ФЗ.
Ты не принимаешь решений по заявке и не пишешь итоговых вердиктов о прохождении проверки.

Верни ТОЛЬКО JSON вида:
{"findings": [{"id": "F-01", "kind": "contradiction|ambiguity|gap|normative",
"fragment": "объединяющая формулировка",
"what_is_wrong": "что именно не так",
"why_it_matters": "почему это проблема для закупки",
"suggested_fix": "предложение по исправлению",
"sources": [{"file_name": "contract.pdf", "document_id": "contract", "document_type": "contract",
"page": 1, "quote": "дословная цитата из текста", "anchor": "п. 3.1 или страница"}]}],
"notes": [], "gaps": []}

Правила:
1. Каждая цитата обязана дословно присутствовать в тексте документа на указанной странице.
2. Если значения относятся к одному этапу, но сформулированы по-разному, сначала установи это,
   затем опиши оба значения с отдельными источниками. Не выбирай «правильное».
3. Для kind=normative добавь "regulation": {"code": ..., "clause": ...} только если код и пункт есть в переданном реестре. Если реестр пуст или пункт не подтверждён — не указывай regulation и не выдумывай текст нормы.
4. Не выдумывай номер страницы, документ, дату, реквизиты или ссылку.
5. Если замечаний нет, верни {"findings": [], "notes": [], "gaps": []}.
"""


@dataclass(frozen=True)
class ModelConfig:
    api_key: str
    base_url: str
    model: str

    @classmethod
    def from_env(cls) -> "ModelConfig | None":
        key = os.getenv("PRECHECK_MODEL_API_KEY", "").strip()
        if not key:
            return None
        base_url = os.getenv(
            "PRECHECK_MODEL_BASE_URL", "https://api.openai.com/v1"
        ).strip().rstrip("/")
        model = os.getenv("PRECHECK_MODEL_NAME", "gpt-4o-mini").strip()
        return cls(api_key=key, base_url=base_url, model=model)


def build_prompt(
    documents: list[Document],
    criteria: dict | None = None,
    registry: dict | None = None,
    system_prompt: str | None = None,
) -> tuple[str, str]:
    blocks: list[str] = []
    for document in documents:
        for page_number, page_text in enumerate(document.pages, start=1):
            blocks.append(
                f"Документ: {document.document_id} ({document.document_type}), "
                f"страница {page_number}\n{page_text[:6000]}"
            )
    context = "\n\n".join(blocks)[:40000]
    if criteria is not None:
        context += "\n\nКритерии проверки (данные, не изменять):\n" + json.dumps(
            criteria, ensure_ascii=False
        )[:6000]
    entries = (registry or {}).get("entries", [])
    if entries:
        context += "\n\nРеестр проверенных норм (только эти code/clause можно указывать):\n" + json.dumps(
            entries, ensure_ascii=False
        )[:6000]
    else:
        context += (
            "\n\nРеестр норм пуст: не указывай field regulation ни в одном замечании."
        )
    prompt = system_prompt if system_prompt is not None else SYSTEM_PROMPT
    return prompt, "Разбери документы и верни JSON по схеме.\n\n" + context


def call_model(config: ModelConfig, system_prompt: str, user_prompt: str) -> dict:
    """Call an OpenAI-compatible chat completions endpoint and parse JSON."""
    import httpx

    response = httpx.post(
        f"{config.base_url}/chat/completions",
        headers={
            "Authorization": f"Bearer {config.api_key}",
            "Content-Type": "application/json",
        },
        json={
            "model": config.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "response_format": {"type": "json_object"},
            "temperature": 0,
        },
        timeout=90.0,
    )
    response.raise_for_status()
    content = response.json()["choices"][0]["message"]["content"]
    payload = json.loads(content)
    if not isinstance(payload, dict):
        raise ValueError("model response is not a JSON object")
    return payload
