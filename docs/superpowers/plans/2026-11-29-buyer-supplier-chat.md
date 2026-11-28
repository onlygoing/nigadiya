# Buyer–supplier chat Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a local two-role chat with text messages and contract attachments.

**Architecture:** A small SQLite-backed module stores messages; FastAPI exposes list/send/download endpoints; React adds one chat section with a role switch.

**Tech Stack:** Python, FastAPI, SQLite, React, TypeScript, Vite.

---

### Task 1: Chat storage

**Files:**
- Create: `backend/app/chat.py`
- Test: `backend/tests/test_chat.py`

- [ ] **Step 1: Write failing tests**

```python
from app import chat

def test_text_message_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("PRECHECK_CHAT_DB_PATH", str(tmp_path / "chat.sqlite3"))
    message = chat.add_text("buyer", "Здравствуйте")
    assert message["sender_role"] == "buyer"
    assert message["kind"] == "text"
    assert chat.list_messages()[0]["text"] == "Здравствуйте"
```

- [ ] **Step 2: Run tests**

Run: `cd backend && .venv/bin/python -m pytest tests/test_chat.py -q`
Expected: FAIL.

- [ ] **Step 3: Implement storage**

Create `backend/app/chat.py` with `db_path()`, `init_db()`, `add_text`,
`add_contract`, `list_messages`, `get_message`, `contract_path`.

- [ ] **Step 4: Run tests**

Run: `cd backend && .venv/bin/python -m pytest tests/test_chat.py -q`
Expected: PASS.

### Task 2: Chat API

**Files:**
- Modify: `backend/app/main.py`
- Test: `backend/tests/test_chat.py`

- [ ] **Step 1: Add API tests**

```python
def test_api_text_and_contract_roundtrip(client, tmp_path):
    response = client.post("/api/chat/text", json={"sender_role": "buyer", "text": "Привет"})
    assert response.status_code == 200
    uploaded = client.post(
        "/api/chat/contract",
        data={"sender_role": "supplier", "text": "Проект договора"},
        files={"file": ("contract.txt", b"Сумма 1000000 руб.", "text/plain")},
    )
    assert uploaded.status_code == 200
    message_id = uploaded.json()["id"]
    downloaded = client.get(f"/api/chat/contract/{message_id}")
    assert downloaded.status_code == 200
    assert downloaded.content == b"Сумма 1000000 руб."
```

- [ ] **Step 2: Implement endpoints**

Add `GET /api/chat`, `POST /api/chat/text`, `POST /api/chat/contract`,
`GET /api/chat/contract/{message_id}` to `backend/app/main.py`.

- [ ] **Step 3: Run all backend tests**

Run: `cd backend && .venv/bin/python -m pytest -q`
Expected: PASS.

### Task 3: Chat UI

**Files:**
- Modify: `frontend/src/checkApi.ts`, `frontend/src/App.tsx`, `frontend/src/styles.css`

- [ ] **Step 1: Add API client**

Add `ChatMessage`, `getChat`, `sendChatText`, `sendChatContract`, `downloadContract`.

- [ ] **Step 2: Add UI section**

Add Section `chat` (08), role tabs, message list, text input, file input,
download button.

- [ ] **Step 3: Build frontend**

Run: `cd frontend && npm run build`
Expected: PASS.

### Task 4: Docs and verification

- [ ] Update README with chat endpoints and data location.
- [ ] Run pytest, npm build, compose config, live browser check.
- [ ] Commit with conventional message and push.
