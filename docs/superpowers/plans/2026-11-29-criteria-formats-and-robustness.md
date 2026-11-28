# Criteria formats and robustness Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans (inline execution chosen by user).

**Goal:** Accept any criteria file extension with a human-readable TXT format, read more document formats, fix Windows temp-file and false-demo bugs, add `START.cmd`.

**Architecture:** Content sniffing turns JSON or TXT into the existing criteria dict; a shared suffix registry drives both document reading and example comparison; model protocol errors are separated from transport errors.

**Tech Stack:** Python 3.12, FastAPI, pytest, React 18 + Vite + TypeScript, Vitest, Docker Compose.

---

### Task 1: TXT criteria parser and content sniffing

**Files:**
- Create: `backend/app/criteria_txt.py`
- Create: `backend/data/examples/criteria-demo-01.txt`
- Modify: `backend/app/criteria.py`
- Modify: `backend/app/checks.py`
- Modify: `backend/app/reference_db.py`
- Test: `backend/tests/test_criteria_txt.py`

- [ ] **Step 1: Write failing tests**

```python
from pathlib import Path
from app.criteria import load_criteria, parse_criteria_data
from app.models import CriteriaSet

ROOT = Path(__file__).resolve().parent.parent
TXT = ROOT / "data" / "examples" / "criteria-demo-01.txt"
JSON = ROOT / "data" / "examples" / "criteria-demo-01.json"


def test_txt_equals_json():
    assert parse_criteria_data(TXT.read_text("utf-8")) == __import__("json").loads(
        JSON.read_text("utf-8")
    )


def test_load_criteria_accepts_txt_and_json():
    assert load_criteria(TXT) == load_criteria(JSON)
```

- [ ] **Step 2: Run tests to verify failure**

Run: `cd backend && .venv/bin/python -m pytest tests/test_criteria_txt.py -q`
Expected: FAIL with `FileNotFoundError` / missing function.

- [ ] **Step 3: Implement `criteria_txt.py`**

Implement `parse_criteria_txt(text: str) -> dict[str, Any]` with:
- `DOC_TYPE_ALIASES` mapping Russian names to `contract/act/protocol/invoice/waybill/other`;
- `_number(token)` converting `1 500 000`, `0,95` to float/int;
- line parser for `набор/версия/кейс/единицы`, `критерий`, `единица`,
  `факт`, `правило`, `формула`;
- `ValueError(f"строка {line_no}: ...")` on bad input;
- returns dict with keys `criteria_set_id/version/case/units/criteria`.

Write `backend/data/examples/criteria-demo-01.txt` using the grammar from the spec, reproducing all five JSON criteria.

- [ ] **Step 4: Implement content sniffing in `criteria.py`**

```python
def parse_criteria_data(text: str) -> dict[str, Any]:
    stripped = text.lstrip()
    if stripped.startswith(("{", "[")):
        data = json.loads(text)
        if not isinstance(data, dict):
            raise ValueError("criteria JSON must be an object")
        return data
    from .criteria_txt import parse_criteria_txt
    return parse_criteria_txt(text)


def load_criteria(path: str | Path) -> CriteriaSet:
    return parse_criteria(parse_criteria_data(Path(path).read_text("utf-8-sig")))
```

In `checks.py::_criteria_id`, replace `json.loads(...)` with `parse_criteria_data(...)`. In `reference_db.py` CLI `from-criteria`, replace direct `json.loads` with `parse_criteria_data`.

- [ ] **Step 5: Run tests**

Run: `cd backend && .venv/bin/python -m pytest tests/test_criteria_txt.py -q`
Expected: PASS (2 tests).

- [ ] **Step 6: Commit**

```bash
git add backend/app/criteria.py backend/app/criteria_txt.py backend/app/checks.py backend/app/reference_db.py backend/data/examples/criteria-demo-01.txt backend/tests/test_criteria_txt.py
git commit -m "feat(criteria): accept any file format with readable TXT"
```

### Task 2: Expand document formats

**Files:**
- Modify: `backend/app/documents.py`
- Modify: `backend/app/checks.py`
- Modify: `backend/app/example_corpus.py`
- Test: `backend/tests/test_documents.py`

- [ ] **Step 1: Write failing tests**

```python
def test_reads_csv_yaml_rtf_odt_ods_pptx(tmp_path):
    (tmp_path / "data.csv").write_text("role;value\namount;100\n", "utf-8")
    (tmp_path / "data.yaml").write_text("amount: 100\n", "utf-8")
    docs = load_documents(tmp_path)
    assert len(docs) == 2
```

- [ ] **Step 2: Run test to verify failure**

Run: `cd backend && .venv/bin/python -m pytest tests/test_documents.py -q`
Expected: FAIL.

- [ ] **Step 3: Implement readers**

In `documents.py` add `SUPPORTED_SUFFIXES` set containing all suffixes from spec. Extend `_read_text`:
- plain text suffixes use `read_text(encoding="utf-8", errors="replace")`;
- `.csv/.tsv` use `csv.reader` and join rows with ` | `;
- `.rtf` strip control words and groups via regex;
- `.odt/.ods/.pptx` use `zipfile.ZipFile` + `ElementTree`, extracting text nodes
  and inserting `--- page N ---` between ODT text:p / ODS table-row / PPTX slide XML parts.
Replace the hardcoded suffix set in `load_documents()` and `example_corpus.SUPPORTED_SUFFIXES` with `documents.SUPPORTED_SUFFIXES`.

- [ ] **Step 4: Run tests**

Run: `cd backend && .venv/bin/python -m pytest tests/test_documents.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/documents.py backend/app/checks.py backend/app/example_corpus.py backend/tests/test_documents.py
git commit -m "feat(documents): read more file formats"
```

### Task 3: Windows-safe example temp files

**Files:**
- Modify: `backend/app/example_corpus.py`
- Test: `backend/tests/test_example_corpus.py`

- [ ] **Step 1: Write test**

```python
def test_load_examples_does_not_hold_open_handles():
    examples = load_examples()
    assert examples and all(document.pages for document in examples)
```

- [ ] **Step 2: Run full example tests**

Run: `cd backend && .venv/bin/python -m pytest tests/test_example_corpus.py -q`
Expected: PASS but code still fragile; next step fixes it.

- [ ] **Step 3: Replace temp file handling**

```python
with tempfile.TemporaryDirectory() as tmpdir:
    for name in names[:max_files]:
        path = Path(tmpdir) / Path(name).name
        path.write_bytes(archive.read(name))
        pages = documents.split_pages(documents._read_text(path))
```

Ensure the loop reads after the file is closed. Keep `document_id=f"example:{name}"`.

- [ ] **Step 4: Re-run tests**

Run: `cd backend && .venv/bin/python -m pytest tests/test_example_corpus.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/example_corpus.py backend/tests/test_example_corpus.py
git commit -m "fix(examples): release temp files before reading"
```

### Task 4: Invalid model JSON must not become demo

**Files:**
- Modify: `backend/app/model_router.py`
- Modify: `backend/app/checks.py`
- Test: `backend/tests/test_model_router.py`

- [ ] **Step 1: Write failing test**

```python
def test_invalid_model_json_is_protocol_error(monkeypatch):
    class FakeResponse:
        status_code = 200
        def raise_for_status(self): pass
        def json(self): return {"choices": [{"message": {"content": "not json"}}]}
    class FakeClient:
        async def __aenter__(self): return self
        async def __aexit__(self, *args): return False
        async def get(self, *args, **kwargs): return FakeResponse()
        async def post(self, *args, **kwargs): return FakeResponse()
    monkeypatch.setattr("app.model_router.httpx.AsyncClient", lambda **kw: FakeClient())
    config = ModelConfig.from_env().with_overrides({"mode": "local", "local_base_url": "http://x", "local_model": "m"})
    result = asyncio.run(ModelRouter(config).analyze("s", "u"))
    assert result.models == []
```

Expected after fix: raises `ModelResponseError`.

- [ ] **Step 2: Run test to verify failure**

Run: `cd backend && .venv/bin/python -m pytest tests/test_model_router.py -q`
Expected: FAIL.

- [ ] **Step 3: Implement error separation**

Add `class ModelResponseError(RuntimeError)`. In `_call`, replace `json.loads(content)` failure and non-dict with `raise ModelResponseError("модель вернула некорректный JSON")`. In `analyze`, catch only transport `Exception` around `_call`; do not catch `ModelResponseError` (re-raise). Keep fallback for transport errors.

In `checks.py`, catch `ModelResponseError` separately:

```python
except ModelResponseError as error:
    mode = config.mode
    model_called = True
    raise ValueError(f"Модель вызвана, но вернула некорректный JSON: {error}") from error
```

The outer `try` in `create_check` will turn this into `status=failed` while preserving `mode` and `model_called` initialized before the try.

- [ ] **Step 4: Run tests**

Run: `cd backend && .venv/bin/python -m pytest tests/test_model_router.py tests/test_checks.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/model_router.py backend/app/checks.py backend/tests/test_model_router.py
git commit -m "fix(model): stop masking invalid model JSON as demo"
```

### Task 5: Frontend, Windows launcher, documentation

**Files:**
- Modify: `frontend/src/App.tsx`
- Modify: `frontend/src/checkApi.ts`
- Modify: `frontend/src/App.test.tsx`
- Modify: `frontend/src/checkApi.test.ts`
- Create: `START.cmd`
- Modify: `README.md`
- Modify: `backend/docs/api.md`
- Modify: `backend/docs/criteria-schema.md`
- Modify: `backend/README.md`

- [ ] **Step 1: Update UI**

In `App.tsx`, replace label `Набор критериев для сверки с примерами (JSON)` with `Набор критериев для сверки с примерами (любой формат: TXT, JSON, CSV…)`; remove `accept` attribute; update no-criteria hint and `demoExampleComparison.disclaimer` in `checkApi.ts` to mention TXT.

- [ ] **Step 2: Update frontend tests**

Change criteria fixture filename in `checkApi.test.ts` to `criteria.txt`; assert form still has field `criteria`. In `App.test.tsx`, assert the input has no `accept` attribute.

- [ ] **Step 3: Add `START.cmd`**

```bat
@echo off
cd /d "%~dp0"
if not exist ".env" copy ".env.example" ".env"
docker compose --profile ollama up --build
if errorlevel 1 (
  echo.
  echo Запуск завершился с ошибкой.
  pause
)
```

- [ ] **Step 4: Update docs**

README: mention any criteria extension, TXT example, expanded formats, `START.cmd`, corrected demo/model_called behavior. `backend/docs/api.md`: `criteria` field accepts any file, content sniffing. `backend/docs/criteria-schema.md`: add TXT grammar section. `backend/README.md`: point to both examples.

- [ ] **Step 5: Commit**

```bash
git add START.cmd README.md backend/docs/api.md backend/docs/criteria-schema.md backend/README.md frontend/src/App.tsx frontend/src/checkApi.ts frontend/src/App.test.tsx frontend/src/checkApi.test.ts
git commit -m "feat(ui): accept any criteria extension and add Windows launcher"
```

### Task 6: Full verification and push

- [ ] **Step 1: Run backend checks**

Run: `cd backend && .venv/bin/python -m pytest -q -W error::ResourceWarning`
Expected: all tests pass.

- [ ] **Step 2: Run frontend checks**

Run: `cd frontend && npm test && npm run test:coverage && npm run build`
Expected: all tests pass and build succeeds.

- [ ] **Step 3: Run infra checks**

Run: `docker compose config -q && bash -n start.sh`
Expected: no output, exit 0.

- [ ] **Step 4: Push**

```bash
git push origin main
```
