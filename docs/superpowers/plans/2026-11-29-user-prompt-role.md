# Пользовательская роль системного промпта: план реализации

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** добавить в веб-интерфейс роль «Пользовательская роль» с пустым системным промптом.

**Architecture:** новый JSON-ассет в `backend/resources/prompts/` появляется в `/api/prompts`; фронтенд подставляет пустой текст при выборе роли; бэкенд добавляет обязательные правила поверх любого введённого текста.

**Tech Stack:** Python/FastAPI, JSON-ресурсы, pytest, React 18, TypeScript, Vitest.

---

### Task 1: Пресет с пустым промптом и тесты бэкенда

**Files:**
- Create: `backend/resources/prompts/user.json`
- Modify: `backend/tests/test_prompt_assets.py`

- [ ] **Step 1: добавить ассет**

`backend/resources/prompts/user.json`:

```json
{
  "id": "user",
  "label": "Пользовательская роль",
  "description": "Пустой промпт — написать инструкцию с нуля",
  "system_prompt": ""
}
```

- [ ] **Step 2: обновить тест набора ролей**

В `backend/tests/test_prompt_assets.py`:

```python
EXPECTED_ROLES = {
    "procurement-officer",
    "lawyer",
    "technical-specialist",
    "editor",
    "user",
}


def test_load_assets_exposes_five_roles() -> None:
    assets = prompt_assets.load_assets()
    assert EXPECTED_ROLES.issubset({asset["id"] for asset in assets})
    for asset in assets:
        assert asset["label"]
        assert asset["description"]
        if asset["id"] != "user":
            assert asset["system_prompt"]
```

- [ ] **Step 3: добавить тест пустого пресета**

```python
def test_user_role_starts_empty_and_keeps_rules() -> None:
    asset = prompt_assets.get_asset("user")
    assert asset is not None
    assert asset["system_prompt"] == ""

    resolved = prompt_assets.resolve_system_prompt(asset_id="user")
    assert resolved["asset_id"] == "user"
    assert "Пользовательская роль" in resolved["label"]
    assert (
        resolved["system_prompt"].strip()
        == prompt_assets.MANDATORY_RULES.strip()
    )
```

- [ ] **Step 4: добавить HTTP-тест результата проверки**

```python
def test_check_result_reports_empty_user_prompt() -> None:
    with _client() as client:
        created = client.post(
            "/api/checks",
            data={"prompt_asset_id": "user"},
            files=[
                _upload("contract.txt", "=== PAGE 1 ===\nСрок: 30 дней."),
            ],
        )
        assert created.status_code == 200
        result = client.get(f"/api/checks/{created.json()['check_id']}")
        assert result.status_code == 200
        prompt = result.json()["prompt"]
        assert prompt["asset_id"] == "user"
        assert (
            prompt["system_prompt"].strip()
            == prompt_assets.MANDATORY_RULES.strip()
        )
```

- [ ] **Step 5: прогнать тесты бэкенда**

Run: `cd backend && .venv/bin/python -m pytest -q -W error::ResourceWarning`
Expected: `136 passed`

- [ ] **Step 6: закоммитить**

```bash
git add backend/resources/prompts/user.json backend/tests/test_prompt_assets.py
git commit -m "feat(prompts): add empty user-authored role"
```

### Task 2: Фронтенд-тест выбора пользовательской роли

**Files:**
- Modify: `frontend/src/App.test.tsx`

- [ ] **Step 1: добавить роль в мок**

После второго элемента массива `PROMPTS`:

```typescript
  {
    id: "user",
    label: "Пользовательская роль",
    description: "Пустой промпт",
    system_prompt: "",
  },
```

- [ ] **Step 2: заменить ожидаемое число ролей**

Заменить все пять вхождений `Доступно ролей: 2.` на `Доступно ролей: 3.`

- [ ] **Step 3: добавить тест очистки и ручного ввода**

```typescript
  it("starts with an empty prompt for the user role", async () => {
    mockFetch();
    render(<App />);

    await waitFor(() => {
      expect(screen.getByText("Доступно ролей: 3.")).toBeInTheDocument();
    });

    fireEvent.change(screen.getByRole("combobox", { name: "Роль модели" }), {
      target: { value: "user" },
    });
    const prompt = screen.getByRole("textbox", { name: "Системный промпт" });
    expect(prompt).toHaveValue("");

    fireEvent.change(prompt, { target: { value: "Проверь только суммы." } });
    expect(prompt).toHaveValue("Проверь только суммы.");
  });
```

- [ ] **Step 4: прогнать фронтенд-тесты**

Run: `cd frontend && npm test`
Expected: `17 passed`

- [ ] **Step 5: закоммитить**

```bash
git add frontend/src/App.test.tsx
git commit -m "test(ui): cover empty user prompt role"
```

### Task 3: Документация

**Files:**
- Modify: `README.md`
- Modify: `backend/docs/api.md`

- [ ] **Step 1: обновить README**

Заменить:

```markdown
Четыре пресета: закупщик, юрист, технический специалист, редактор. Промпт можно
редактировать прямо в интерфейсе.
```

на:

```markdown
Пять ролей: закупщик, юрист, технический специалист, редактор и
«Пользовательская роль» с пустым промптом. Промпт можно редактировать прямо
в интерфейсе; пользовательскую роль можно написать с нуля.
```

- [ ] **Step 2: обновить backend/docs/api.md**

Заменить текст про четыре пресета на:

```markdown
Пять ролей: `procurement-officer` (специалист по закупкам), `lawyer`
(юрист), `technical-specialist` (технический специалист), `editor` (редактор)
и `user` (пользовательская роль с пустым текстом).
```

- [ ] **Step 3: закоммитить**

```bash
git add README.md backend/docs/api.md
git commit -m "docs: describe empty user prompt role"
```

### Task 4: Финальная проверка

- [ ] **Step 1: backend**

Run: `cd backend && .venv/bin/python -m pytest -q -W error::ResourceWarning`
Expected: `136 passed`

- [ ] **Step 2: frontend**

Run: `cd frontend && npm run test:coverage && npm run build`
Expected: тесты зелёные, сборка успешна.

- [ ] **Step 3: инфраструктура**

Run: `docker compose config -q && bash -n start.sh`
Expected: без вывода, код 0.

- [ ] **Step 4: CLI**

Run: `cd backend && .venv/bin/python -m app.prompt_assets list`
Expected: пять строк, включая `user: Пользовательская роль`.

- [ ] **Step 5: push**

```bash
git push origin main
```
