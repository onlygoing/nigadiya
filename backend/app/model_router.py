"""Single entry point for every model call and the privacy pass."""

from __future__ import annotations

import json
from dataclasses import dataclass

import httpx

from .model_config import EndpointConfig, ModelConfig
from .privacy import redact


# Constrain the native Ollama response to the fields consumed by the report.
# Keep optional legal references available for procurement-specific findings.
def _report_schema() -> dict:
    text = {"type": "string"}
    def record(properties, required):
        return {"type": "object", "properties": properties, "required": required, "additionalProperties": False}

    source = record({"document_id": text, "file_name": text, "page": {"type": "integer", "minimum": 1}, "quote": text},
                    ["document_id", "page", "quote"])
    finding = record({
        "kind": {"enum": ["contradiction", "ambiguity", "gap", "normative"]},
        "what_is_wrong": text, "why_it_matters": text, "suggested_fix": text,
        "sources": {"type": "array", "items": source, "minItems": 1},
        "regulation": record({"code": text, "clause": text}, ["code", "clause"]),
    }, ["kind", "what_is_wrong", "why_it_matters", "suggested_fix", "sources"])
    strings = {"type": "array", "items": text}
    return record({"findings": {"type": "array", "items": finding}, "notes": strings, "gaps": strings}, ["findings"])


def decide_flow(config: ModelConfig, *, local_ok: bool, global_ok: bool) -> list[str]:
    if config.mode == "local":
        return ["local"] if local_ok else []
    if config.mode == "global":
        return ["global"] if global_ok else []
    if local_ok and global_ok:
        return ["local", "global"]
    if local_ok:
        return ["local"]
    if global_ok:
        return ["global"]
    return []


@dataclass
class RouterResult:
    payload: dict
    models: list[str]
    privacy: dict
    warnings: list[str]


class ModelResponseError(RuntimeError):
    """The model answered, but its payload is not valid JSON."""


class ModelRouter:
    def __init__(self, config: ModelConfig) -> None:
        self.config = config

    async def status(self) -> dict[str, bool]:
        result = {"local": False, "global": False}
        async with httpx.AsyncClient(timeout=5.0) as client:
            result["local"] = await self._reachable(
                client, self.config.local.base_url, None
            )
            if self.config.global_endpoint:
                result["global"] = await self._reachable(
                    client,
                    self.config.global_endpoint.base_url,
                    self.config.global_endpoint.api_key,
                )
        return result

    @staticmethod
    async def _reachable(
        client: httpx.AsyncClient, base_url: str, key: str | None
    ) -> bool:
        headers = {"Authorization": f"Bearer {key}"} if key else {}
        try:
            response = await client.get(f"{base_url}/models", headers=headers)
            return response.status_code == 200
        except httpx.HTTPError:
            return False

    async def analyze(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        local_ok: bool | None = None,
        global_ok: bool | None = None,
    ) -> RouterResult:
        if local_ok is None or global_ok is None:
            status = await self.status()
            local_ok = status["local"]
            global_ok = status["global"]

        flow = decide_flow(self.config, local_ok=local_ok, global_ok=global_ok)
        warnings: list[str] = []
        if not flow:
            return RouterResult(
                payload={},
                models=[],
                privacy={},
                warnings=["Ни одна модель недоступна — демо-режим."],
            )
        if self.config.mode == "hybrid" and len(flow) == 1:
            warnings.append(
                f"Доступна только {flow[0]} модель — гибридный режим недоступен."
            )

        # Local model is trusted with the original text; the global model only
        # ever receives the masked version, in every mode.
        safe_prompt, privacy_report = redact(user_prompt, self.config.privacy_level)
        privacy = privacy_report.to_dict()
        payload: dict = {}
        called: list[str] = []

        if "local" in flow:
            called.append("local")
            try:
                payload = await self._call(
                    self.config.local, system_prompt, user_prompt
                )
            except ModelResponseError as error:
                error.models = list(called)
                raise
            except Exception as error:
                called.remove("local")
                warnings.append(f"Локальная модель недоступна: {_brief(error)}")
                if "global" not in flow and global_ok and self.config.global_endpoint:
                    flow = ["global"]

        if "global" in flow and self.config.global_endpoint:
            global_system = system_prompt
            if called:
                local_payload = json.dumps(payload, ensure_ascii=False)
                safe_local, _ = redact(local_payload, self.config.privacy_level)
                global_system += (
                    "\nСравни свои находки с findings локальной модели. "
                    "Не выдумывай реквизиты и цитаты.\n"
                    f"Findings локальной модели (маскированные): {safe_local[:12000]}"
                )
            called.append("global")
            try:
                payload = await self._call(
                    self.config.global_endpoint, global_system, safe_prompt
                )
            except ModelResponseError as error:
                error.models = list(called)
                raise
            except Exception as error:
                called.remove("global")
                if not called:
                    raise
                warnings.append(f"Глобальная модель недоступна: {_brief(error)}")

        return RouterResult(
            payload=payload,
            models=called,
            privacy=privacy,
            warnings=warnings,
        )

    @staticmethod
    async def _call(endpoint: EndpointConfig | None, system: str, user: str) -> dict:
        if endpoint is None:
            raise ValueError("Model endpoint is not configured")
        # The Windows launcher uses native Ollama with Gemma. Request the final
        # JSON directly so reasoning does not exhaust the response budget.
        if endpoint.base_url.rstrip("/") in {"http://127.0.0.1:11434/v1", "http://localhost:11434/v1"} and endpoint.model.startswith("gemma4:"):
            async with httpx.AsyncClient(timeout=300.0, trust_env=False) as client:
                response = await client.post(
                    endpoint.base_url.removesuffix("/v1") + "/api/chat",
                    json={
                        "model": endpoint.model,
                        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                        "format": _report_schema(),
                        "stream": False,
                        "think": False,
                        "options": {"temperature": 0, "num_predict": 3600},
                    },
                )
                response.raise_for_status()
                body = response.json()
                if body.get("done_reason") == "length":
                    raise ValueError("Ответ модели оборвался по лимиту длины. Отчёт по комплекту не сформирован.")
                try:
                    payload = json.loads(body["message"]["content"])
                except json.JSONDecodeError as error:
                    raise ValueError("Ответ модели не удалось прочитать. Отчёт по комплекту не сформирован.") from error
                if not isinstance(payload, dict) or not isinstance(payload.get("findings"), list):
                    raise ValueError("Модель вернула отчёт без списка замечаний")
                return payload
        async with httpx.AsyncClient(timeout=300.0) as client:
            response = await client.post(
                f"{endpoint.base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {endpoint.api_key or 'ollama'}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": endpoint.model,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                    "response_format": {"type": "json_object"},
                    "temperature": 0,
                    "max_tokens": 1200,
                },
            )
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"]
        try:
            payload = json.loads(content)
        except (TypeError, ValueError) as error:
            raise ModelResponseError("модель вернула некорректный JSON") from error
        if not isinstance(payload, dict):
            raise ModelResponseError("модель вернула не JSON-объект")
        return payload


def _brief(error: Exception) -> str:
    text = str(error).replace("\n", " ")[:160]
    return text
