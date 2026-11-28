# Model routing, secrets and cross-platform start — Phase 1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add Ollama-first local/global/hybrid model routing with adaptive confidentiality masking, UI key entry and one-command startup on Windows and Linux.

**Architecture:** A single `ModelRouter` in the backend owns every model call and privacy pass. FastAPI accepts per-request overrides as form fields; React keeps typed keys in memory only. Nginx proxies `/api` to the backend so the browser uses one origin. Docker Compose and two launcher scripts provide identical startup on both OSes.

**Tech Stack:** Python 3.12, FastAPI, httpx, pytest, React 18 + Vite + TypeScript, nginx, Docker Compose, PowerShell, bash.

Reference spec: `docs/superpowers/specs/2026-11-28-model-routing-and-spellcheck-design.md`.

---

### Task 1: Configuration and mode resolution

**Files:**
- Create: `backend/app/model_config.py`
- Test: `backend/tests/test_model_config.py`

- [ ] **Step 1: Write the failing test**

```python
# backend/tests/test_model_config.py
import pytest

from app.model_config import (
    EndpointConfig,
    ModelConfig,
    PrivacyLevel,
    resolve_mode,
)


def test_defaults_are_hybrid_and_balanced(monkeypatch):
    for name in (
        "PRECHECK_MODEL_MODE",
        "PRECHECK_PRIVACY_LEVEL",
        "PRECHECK_LOCAL_BASE_URL",
        "PRECHECK_LOCAL_MODEL",
        "PRECHECK_MODEL_API_KEY",
        "PRECHECK_MODEL_BASE_URL",
        "PRECHECK_MODEL_NAME",
    ):
        monkeypatch.delenv(name, raising=False)
    config = ModelConfig.from_env()
    assert config.mode == "hybrid"
    assert config.privacy_level == PrivacyLevel.BALANCED
    assert config.local.base_url == "http://localhost:11434/v1"


def test_global_disabled_when_key_empty(monkeypatch):
    monkeypatch.delenv("PRECHECK_MODEL_API_KEY", raising=False)
    config = ModelConfig.from_env()
    assert config.global_endpoint is None


def test_resolve_mode_rejects_unknown():
    with pytest.raises(ValueError):
        resolve_mode("magic")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/test_model_config.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.model_config'`

- [ ] **Step 3: Write minimal implementation**

```python
# backend/app/model_config.py
from __future__ import annotations

import os
from dataclasses import dataclass, replace
from enum import Enum


class PrivacyLevel(str, Enum):
    OFF = "off"
    BALANCED = "balanced"
    STRICT = "strict"


MODES = ("local", "global", "hybrid")


def resolve_mode(value: str) -> str:
    mode = value.strip().lower()
    if mode not in MODES:
        raise ValueError(f"Unknown model mode: {value}")
    return mode


def resolve_privacy(value: str) -> PrivacyLevel:
    return PrivacyLevel(value.strip().lower())


@dataclass(frozen=True)
class EndpointConfig:
    base_url: str
    model: str
    api_key: str = ""

    @property
    def enabled(self) -> bool:
        return bool(self.api_key) or "localhost" in self.base_url or "host.docker.internal" in self.base_url


@dataclass(frozen=True)
class ModelConfig:
    mode: str
    privacy_level: PrivacyLevel
    local: EndpointConfig
    global_endpoint: EndpointConfig | None

    @classmethod
    def from_env(cls) -> "ModelConfig":
        mode = resolve_mode(os.getenv("PRECHECK_MODEL_MODE", "hybrid"))
        privacy = resolve_privacy(os.getenv("PRECHECK_PRIVACY_LEVEL", "balanced"))
        local = EndpointConfig(
            base_url=os.getenv(
                "PRECHECK_LOCAL_BASE_URL", "http://localhost:11434/v1"
            ).strip().rstrip("/"),
            model=os.getenv("PRECHECK_LOCAL_MODEL", "qwen2.5:3b").strip(),
        )
        key = os.getenv("PRECHECK_MODEL_API_KEY", "").strip()
        global_endpoint = None
        if key:
            global_endpoint = EndpointConfig(
                base_url=os.getenv(
                    "PRECHECK_MODEL_BASE_URL", "https://api.openai.com/v1"
                ).strip().rstrip("/"),
                model=os.getenv("PRECHECK_MODEL_NAME", "gpt-4o-mini").strip(),
                api_key=key,
            )
        return cls(mode=mode, privacy_level=privacy, local=local, global_endpoint=global_endpoint)

    def with_overrides(self, overrides: dict | None) -> "ModelConfig":
        if not overrides:
            return self
        mode = resolve_mode(overrides.get("mode") or self.mode)
        privacy = resolve_privacy(overrides.get("privacy_level") or self.privacy_level.value)
        local = self.local
        if overrides.get("local_base_url") or overrides.get("local_model"):
            local = replace(
                local,
                base_url=(overrides.get("local_base_url") or local.base_url).rstrip("/"),
                model=overrides.get("local_model") or local.model,
            )
        global_endpoint = self.global_endpoint
        key = overrides.get("global_api_key")
        if key:
            global_endpoint = replace(
                global_endpoint or EndpointConfig(
                    base_url="https://api.openai.com/v1", model="gpt-4o-mini"
                ),
                api_key=key,
                base_url=(overrides.get("global_base_url")
                          or (global_endpoint.base_url if global_endpoint else "https://api.openai.com/v1")
                          ).rstrip("/"),
                model=overrides.get("global_model")
                or (global_endpoint.model if global_endpoint else "gpt-4o-mini"),
            )
        elif overrides.get("global_base_url") and global_endpoint:
            global_endpoint = replace(
                global_endpoint, base_url=overrides["global_base_url"].rstrip("/")
            )
        return replace(
            self,
            mode=mode,
            privacy_level=privacy,
            local=local,
            global_endpoint=global_endpoint,
        )
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd backend && python -m pytest tests/test_model_config.py -q`
Expected: `3 passed`

- [ ] **Step 5: Commit**

```bash
git add backend/app/model_config.py backend/tests/test_model_config.py
git commit -m "feat(models): add configuration and mode resolution"
```

---

### Task 2: Adaptive confidentiality masking

**Files:**
- Create: `backend/app/privacy.py`
- Test: `backend/tests/test_privacy.py`

- [ ] **Step 1: Write the failing test**

```python
# backend/tests/test_privacy.py
from app.model_config import PrivacyLevel
from app.privacy import redact


def test_balanced_masks_inn_and_phone():
    text = "ИНН 7707083893, тел. +7 999 123-45-67, сумма 100000 руб."
    safe, report = redact(text, PrivacyLevel.BALANCED)
    assert "7707083893" not in safe
    assert "123-45-67" not in safe
    assert "100000" in safe
    assert "inn" in report.categories
    assert "phone" in report.categories


def test_strict_drops_fragment_with_amount():
    text = "Сумма 100000 руб. Срок 10 дней."
    safe, report = redact(text, PrivacyLevel.STRICT)
    assert "100000" not in safe
    assert "10 дней" in safe
    assert report.dropped_fragments == 1


def test_off_keeps_text():
    text = "ИНН 7707083893"
    safe, report = redact(text, PrivacyLevel.OFF)
    assert safe == text
    assert report.redacted_count == 0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/test_privacy.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.privacy'`

- [ ] **Step 3: Write minimal implementation**

```python
# backend/app/privacy.py
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .model_config import PrivacyLevel


@dataclass
class RedactionReport:
    redacted_count: int = 0
    categories: list[str] = field(default_factory=list)
    dropped_fragments: int = 0

    def to_dict(self) -> dict:
        return {
            "redacted_count": self.redacted_count,
            "categories": sorted(set(self.categories)),
            "dropped_fragments": self.dropped_fragments,
        }


PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("inn", re.compile(r"\b\d{10}(?:\d{2})?\b")),
    ("phone", re.compile(r"\+7[\s\-()]*\d{3}[\s\-()]*\d{3}[\s\-()]*\d{2}[\s\-()]*\d{2}")),
    ("fio", re.compile(r"\b[А-ЯЁ][а-яё]+\s+[А-ЯЁ]\.\s*[А-ЯЁ]\.")),
    ("requisites", re.compile(r"\b(?:р/с|сч[её]т|БИК|КПП|ОГРН)\b[^\n]{0,40}", re.I)),
    ("address", re.compile(r"\b(?:ул\.|улица|проспект|пр-т|д\.|дом)\s+[^\n,]{2,40}", re.I)),
]

AMOUNT = re.compile(r"\b\d[\d\s]*(?:[.,]\d+)?\s*(?:руб|₽|тыс|млн)\b", re.I)


def redact(text: str, level: PrivacyLevel) -> tuple[str, RedactionReport]:
    report = RedactionReport()
    if level == PrivacyLevel.OFF:
        return text, report

    safe = text
    for category, pattern in PATTERNS:
        safe, count = pattern.subn(f"[{category.upper()}]", safe)
        if count:
            report.redacted_count += count
            report.categories.append(category)

    if level == PrivacyLevel.STRICT:
        chunks: list[str] = []
        for fragment in safe.split("\n\n"):
            if AMOUNT.search(fragment):
                chunks.append("[DROPPED_SENSITIVE_FRAGMENT]")
                report.dropped_fragments += 1
            else:
                chunks.append(fragment)
        safe = "\n\n".join(chunks)
    return safe, report
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd backend && python -m pytest tests/test_privacy.py -q`
Expected: `3 passed`

- [ ] **Step 5: Commit**

```bash
git add backend/app/privacy.py backend/tests/test_privacy.py
git commit -m "feat(privacy): add adaptive text masking"
```

---

### Task 3: Model router with local/global/hybrid and status

**Files:**
- Create: `backend/app/model_router.py`
- Test: `backend/tests/test_model_router.py`

- [ ] **Step 1: Write the failing test**

```python
# backend/tests/test_model_router.py
import pytest

from app.model_config import EndpointConfig, ModelConfig, PrivacyLevel
from app.model_router import ModelRouter, decide_flow


def test_hybrid_with_both_endpoints_uses_local_then_global():
    cfg = ModelConfig(
        mode="hybrid",
        privacy_level=PrivacyLevel.BALANCED,
        local=EndpointConfig("http://local/v1", "qwen"),
        global_endpoint=EndpointConfig("http://global/v1", "gpt", "key"),
    )
    assert decide_flow(cfg, local_ok=True, global_ok=True) == ["local", "global"]


def test_hybrid_falls_back_to_reachable_endpoint():
    cfg = ModelConfig(
        mode="hybrid",
        privacy_level=PrivacyLevel.BALANCED,
        local=EndpointConfig("http://local/v1", "qwen"),
        global_endpoint=EndpointConfig("http://global/v1", "gpt", "key"),
    )
    assert decide_flow(cfg, local_ok=False, global_ok=True) == ["global"]
    assert decide_flow(cfg, local_ok=True, global_ok=False) == ["local"]


def test_global_mode_never_calls_local():
    cfg = ModelConfig(
        mode="global",
        privacy_level=PrivacyLevel.BALANCED,
        local=EndpointConfig("http://local/v1", "qwen"),
        global_endpoint=EndpointConfig("http://global/v1", "gpt", "key"),
    )
    assert decide_flow(cfg, local_ok=True, global_ok=True) == ["global"]


@pytest.mark.asyncio
async def test_status_marks_unreachable(monkeypatch):
    cfg = ModelConfig(
        mode="hybrid",
        privacy_level=PrivacyLevel.BALANCED,
        local=EndpointConfig("http://local/v1", "qwen"),
        global_endpoint=EndpointConfig("http://global/v1", "gpt", "key"),
    )
    router = ModelRouter(cfg)

    async def fake_head(self, url, **kwargs):
        class R:
            status_code = 200 if "local" in url else 500
        return R()

    monkeypatch.setattr("httpx.AsyncClient.get", fake_head)
    status = await router.status()
    assert status["local"] is True
    assert status["global"] is False
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/test_model_router.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.model_router'`

- [ ] **Step 3: Write minimal implementation**

```python
# backend/app/model_router.py
from __future__ import annotations

from dataclasses import dataclass

import httpx

from .model_config import EndpointConfig, ModelConfig
from .privacy import redact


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
                    client, self.config.global_endpoint.base_url,
                    self.config.global_endpoint.api_key,
                )
        return result

    @staticmethod
    async def _reachable(client: httpx.AsyncClient, base_url: str, key: str | None) -> bool:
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
                payload={}, models=[], privacy={},
                warnings=["Ни одна модель недоступна — демо-режим."],
            )
        if self.config.mode == "hybrid" and len(flow) == 1:
            warnings.append(
                f"Доступна только {flow[0]} модель — гибридный режим недоступен."
            )

        safe_prompt = user_prompt
        privacy_report = None
        if "local" in flow:
            safe_prompt, privacy_report = redact(user_prompt, self.config.privacy_level)
            payload = await self._call(self.config.local, system_prompt, safe_prompt)
            if "global" in flow:
                global_system = (
                    system_prompt
                    + "\nСравни findings локальной модели с безопасным текстом. "
                    "Не выдумывай реквизиты и цитаты."
                )
                payload = await self._call(
                    self.config.global_endpoint, global_system, safe_prompt
                )
        else:
            payload = await self._call(
                self.config.global_endpoint, system_prompt, safe_prompt
            )

        return RouterResult(
            payload=payload,
            models=flow,
            privacy=privacy_report.to_dict() if privacy_report else {"redacted_count": 0},
            warnings=warnings,
        )

    @staticmethod
    async def _call(endpoint: EndpointConfig | None, system: str, user: str) -> dict:
        if endpoint is None:
            raise ValueError("Model endpoint is not configured")
        import json

        async with httpx.AsyncClient(timeout=90.0) as client:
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
                },
            )
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"]
        payload = json.loads(content)
        if not isinstance(payload, dict):
            raise ValueError("model response is not a JSON object")
        return payload
```

- [ ] **Step 4: Run tests and fix async plugin requirement**

Add `pytest-asyncio` to `backend/requirements.txt`:
```
pytest-asyncio>=0.23
```
Run: `cd backend && python -m pytest tests/test_model_router.py -q`
Expected: `4 passed`

- [ ] **Step 5: Commit**

```bash
git add backend/app/model_router.py backend/tests/test_model_router.py backend/requirements.txt
git commit -m "feat(models): add local/global/hybrid router"
```

---

### Task 4: Wire router into the check API

**Files:**
- Modify: `backend/app/checks.py:118-180`
- Modify: `backend/app/main.py:120-141`
- Modify: `backend/tests/test_api.py`

- [ ] **Step 1: Write the failing test**

```python
# add to backend/tests/test_api.py
def test_check_response_includes_model_metadata(monkeypatch):
    from app import checks

    calls = []

    async def fake_analyze(self, system, user, **kwargs):
        calls.append(kwargs)
        from app.model_router import RouterResult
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/test_api.py -q -k model_metadata`
Expected: FAIL — `create_check() got an unexpected keyword argument 'overrides'`

- [ ] **Step 3: Modify `create_check`**

Change its signature and model block to:

```python
def create_check(
    files: list[tuple[str, bytes]],
    criteria_bytes: bytes | None = None,
    overrides: dict | None = None,
) -> dict[str, Any]:
    from .model_config import ModelConfig
    from .model_router import ModelRouter

    check_id = str(uuid.uuid4())
    try:
        if not files:
            raise ValueError("No files uploaded")
        criteria_id, criteria = _criteria_id(criteria_bytes)
        with tempfile.TemporaryDirectory() as tmp:
            documents, file_names, warnings = _read_package(files, Path(tmp))
        if not documents:
            raise ValueError("No readable documents in the package")

        registry = _load_registry()
        config = ModelConfig.from_env().with_overrides(overrides)
        payload: dict[str, Any] | None = None
        mode = "demo"
        model_called = False
        models: list[str] = []
        privacy: dict = {"redacted_count": 0}
        if config.mode != "demo" and (config.local.enabled or config.global_endpoint):
            system_prompt, user_prompt = model_module.build_prompt(
                documents, criteria, registry
            )
            router_result = __import__("asyncio").run(
                ModelRouter(config).analyze(system_prompt, user_prompt)
            )
            payload = router_result.payload
            mode = config.mode
            models = router_result.models
            privacy = router_result.privacy
            warnings.extend(router_result.warnings)
            model_called = bool(router_result.models)
        # ... existing analyze/validate/verify/result code unchanged ...
        return _result(
            check_id,
            "completed",
            mode=mode,
            model_called=model_called,
            models=models,
            privacy=privacy,
            criteria_set_id=criteria_id,
            pages=pages,
            findings=[finding.to_dict() for finding in findings],
            documents=documents_payload,
            warnings=warnings,
            notes=(payload or {}).get("notes", []),
            gaps=(payload or {}).get("gaps", []),
        )
```

Keep all existing exception handlers unchanged.

- [ ] **Step 4: Add status endpoint and form overrides**

In `backend/app/main.py`:

```python
from .model_config import ModelConfig
from .model_router import ModelRouter
import asyncio

@app.get("/api/models/status")
def models_status() -> dict[str, bool]:
    return asyncio.run(ModelRouter(ModelConfig.from_env()).status())

@app.post("/api/checks")
async def post_check(
    files: list[UploadFile] = File(...),
    criteria: UploadFile | None = File(None),
    mode: str | None = Form(None),
    privacy_level: str | None = Form(None),
    local_base_url: str | None = Form(None),
    local_model: str | None = Form(None),
    global_api_key: str | None = Form(None),
    global_base_url: str | None = Form(None),
    global_model: str | None = Form(None),
) -> dict:
    overrides = {
        key: value
        for key, value in {
            "mode": mode,
            "privacy_level": privacy_level,
            "local_base_url": local_base_url,
            "local_model": local_model,
            "global_api_key": global_api_key,
            "global_base_url": global_base_url,
            "global_model": global_model,
        }.items()
        if value is not None
    }
    # ... existing upload reading unchanged ...
    return create_check(uploads, criteria_bytes, overrides=overrides)
```

Add `Form` to the existing `from fastapi import File, UploadFile` import.

- [ ] **Step 5: Run tests**

Run: `cd backend && python -m pytest -q`
Expected: all tests pass, including `57` original tests plus new ones.

- [ ] **Step 6: Commit**

```bash
git add backend/app/checks.py backend/app/main.py backend/tests/test_api.py
git commit -m "feat(api): expose model mode and privacy metadata"
```

---

### Task 5: Frontend controls and same-origin API

**Files:**
- Modify: `frontend/src/checkApi.ts`
- Modify: `frontend/src/App.tsx`
- Modify: `frontend/vite.config.ts`
- Modify: `frontend/nginx.conf`

- [ ] **Step 1: Extend API types and submit payload**

In `frontend/src/checkApi.ts`:

```ts
export type ModelMode = "local" | "global" | "hybrid";
export type PrivacyLevel = "off" | "balanced" | "strict";

export interface ModelOptions {
  mode: ModelMode;
  privacyLevel: PrivacyLevel;
  globalApiKey?: string;
  globalBaseUrl?: string;
  globalModel?: string;
  localBaseUrl?: string;
  localModel?: string;
}

export interface modelsStatus {
  local: boolean;
  global: boolean;
}

export async function getModelsStatus(base: string): Promise<modelsStatus> {
  const response = await fetch(`${base.replace(/\/$/, "")}/api/models/status`);
  if (!response.ok) throw new Error(`models/status вернул ${response.status}`);
  return response.json();
}
```

Change `submitCheck` to accept `options: ModelOptions` and append fields:

```ts
export async function submitCheck(
  base: string,
  files: File[],
  options: ModelOptions,
): Promise<CheckResponse> {
  const form = new FormData();
  files.forEach((file) => form.append("files", file, file.name));
  form.append("mode", options.mode);
  form.append("privacy_level", options.privacyLevel);
  if (options.globalApiKey) form.append("global_api_key", options.globalApiKey);
  if (options.globalBaseUrl) form.append("global_base_url", options.globalBaseUrl);
  if (options.globalModel) form.append("global_model", options.globalModel);
  if (options.localBaseUrl) form.append("local_base_url", options.localBaseUrl);
  if (options.localModel) form.append("local_model", options.localModel);
  // ... existing fetch and response handling unchanged ...
}
```

- [ ] **Step 2: Change default API base and add controls**

In `frontend/src/App.tsx`:
- `const [apiBase, setApiBase] = useState("/api");`
- add states `mode`, `privacyLevel`, `globalApiKey`, `globalBaseUrl`, `globalModel`, `showKey`, `modelsStatus`.
- load status via `useEffect(() => { getModelsStatus(apiBase).then(setModelsStatus).catch(() => {}); }, [apiBase]);`
- render selects for `mode` (`local`, `global`, `hybrid`) and `privacyLevel` (`off`, `balanced`, `strict`).
- render password input:

```tsx
<label className="input-line">
  API-ключ (глобальная модель)
  <span className="key-field">
    <input
      type={showKey ? "text" : "password"}
      value={globalApiKey}
      placeholder="••••••••"
      onChange={(event) => setGlobalApiKey(event.target.value)}
      autoComplete="off"
    />
    <button type="button" onClick={() => setShowKey((value) => !value)}>
      {showKey ? "Скрыть" : "Показать"}
    </button>
  </span>
</label>
```

- update the submit call: `submitCheck(apiBase, files, { mode, privacyLevel, globalApiKey, globalBaseUrl, globalModel })`.
- show status badges: `Локальная: {modelsStatus?.local ? "OK" : "нет"} · Глобальная: {modelsStatus?.global ? "OK" : "нет"}`.

- [ ] **Step 3: Proxy `/api` in dev and production**

`frontend/vite.config.ts`:

```ts
export default defineConfig({
  plugins: [react()],
  base: './',
  server: {
    proxy: {
      '/api': 'http://localhost:8000',
    },
  },
});
```

`frontend/nginx.conf`:

```nginx
server {
    listen 80;
    server_name _;
    root /usr/share/nginx/html;
    index index.html;

    location /api/ {
        proxy_pass http://backend:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        client_max_body_size 50m;
    }

    location / {
        try_files $uri $uri/ /index.html;
    }
}
```

- [ ] **Step 4: Verify build**

Run: `cd frontend && npm run build`
Expected: successful build, no TypeScript errors.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/checkApi.ts frontend/src/App.tsx frontend/vite.config.ts frontend/nginx.conf
git commit -m "feat(ui): add model controls and masked key field"
```

---

### Task 6: Cross-platform startup and configuration

**Files:**
- Modify: `docker-compose.yml`
- Modify: `.env.example`
- Create: `start.sh`
- Create: `start.ps1`
- Modify: `README.md`

- [ ] **Step 1: Update environment template**

`.env.example`:

```dotenv
# Model routing: local | global | hybrid
PRECHECK_MODEL_MODE=hybrid
# Privacy: off | balanced | strict
PRECHECK_PRIVACY_LEVEL=balanced

# Local Ollama (running on the host)
PRECHECK_LOCAL_BASE_URL=http://host.docker.internal:11434/v1
PRECHECK_LOCAL_MODEL=qwen2.5:3b

# Global OpenAI-compatible endpoint (leave key empty to disable)
PRECHECK_MODEL_API_KEY=
PRECHECK_MODEL_BASE_URL=https://api.openai.com/v1
PRECHECK_MODEL_NAME=gpt-4o-mini
```

- [ ] **Step 2: Extend Compose**

Add to `backend.environment`:
```yaml
      PRECHECK_MODEL_MODE: ${PRECHECK_MODEL_MODE:-hybrid}
      PRECHECK_PRIVACY_LEVEL: ${PRECHECK_PRIVACY_LEVEL:-balanced}
      PRECHECK_LOCAL_BASE_URL: ${PRECHECK_LOCAL_BASE_URL:-http://host.docker.internal:11434/v1}
      PRECHECK_LOCAL_MODEL: ${PRECHECK_LOCAL_MODEL:-qwen2.5:3b}
```
Add to `backend`:
```yaml
    extra_hosts:
      - "host.docker.internal:host-gateway"
```
Remove backend port publishing (frontend proxies `/api`); keep `8000:8000` only if debugging is needed. Frontend stays on `8080:80`.

- [ ] **Step 3: Add launchers**

`start.sh`:
```bash
#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
[ -f .env ] || cp .env.example .env
docker compose up --build
```

`start.ps1`:
```powershell
Set-Location $PSScriptRoot
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
docker compose up --build
```

- [ ] **Step 4: Update README**

Replace the local run section with `./start.sh` (Linux/macOS) and `.\start.ps1` (Windows), document `http://localhost:8080`, host Ollama requirement, and note that the API base defaults to `/api`.

- [ ] **Step 5: Verify**

Run: `docker compose config -q && bash -n start.sh && python3 -c "print('ps1 syntax only checkable on Windows')"`
Expected: exit code 0.

- [ ] **Step 6: Commit**

```bash
git add docker-compose.yml .env.example start.sh start.ps1 README.md
git commit -m "build: add cross-platform startup and model config"
```

---

### Task 7: End-to-end verification

- [ ] **Step 1: Backend tests**

Run: `cd backend && python -m pytest -q`
Expected: all tests pass.

- [ ] **Step 2: Frontend build**

Run: `cd frontend && npm ci && npm run build`
Expected: success.

- [ ] **Step 3: Compose config**

Run: `docker compose config -q`
Expected: exit 0.

- [ ] **Step 4: Start and smoke test**

Run: `./start.sh` in background, then:
```
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8080/
curl -s http://127.0.0.1:8080/api/health
curl -s http://127.0.0.1:8080/api/models/status
```
Expected: `200`, `{"status":"ok"}`, JSON with `local` and `global` booleans.

- [ ] **Step 5: Commit verification notes**

No code change; report results to the user.

---

## Self-review

- Spec sections 2 (cross-platform), 3 (router, modes, status, privacy, config), 4 (keys), 5 (response fields) are covered by Tasks 1–6.
- Section 6 (spelling check) is intentionally deferred to a second plan because it is an independent subsystem.
- All type names used later (`ModelConfig`, `PrivacyLevel`, `RouterResult`, `ModelOptions`) are defined in earlier tasks.
- No placeholders remain.
