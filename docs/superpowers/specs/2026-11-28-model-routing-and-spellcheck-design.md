# Model routing, secrets and spellcheck — design

Date: 2026-11-28
Status: approved by user

## 1. Scope

Two hackathon themes are in scope, implemented in order:

1. **Procurement pre-check (existing backend)** — keep the current traceable
   pipeline, add local/global/hybrid model routing, adaptive confidentiality
   filtering, UI controls for keys and modes, and one-command cross-platform
   startup.
2. **Spelling and reference check (new)** — a second service mode that finds
   errors in official letters and suggests corrections without modifying the
   source text, using three reference tables (toponyms, organisations,
   FIO + position).

## 2. Cross-platform startup

- Root scripts `start.sh` (Linux/macOS) and `start.ps1` (Windows) create `.env`
  from `.env.example` when missing, then run `docker compose up --build`.
- The browser always uses one URL: `http://localhost:8080`. The frontend calls
  same-origin `/api`; nginx proxies `/api` to `backend:8000`. Vite dev server
  uses an equivalent proxy, so `apiBase` defaults to `/api` instead of a
  hardcoded `http://127.0.0.1:8000`.
- Ollama runs on the host. In Compose the backend reaches it at
  `http://host.docker.internal:11434/v1`; Linux gets
  `extra_hosts: ["host.docker.internal:host-gateway"]`. Native runs use
  `http://localhost:11434/v1`.

## 3. Model router

A single `app/model_router.py` owns all model calls.

### Modes

| Mode | Behaviour |
|---|---|
| `local` | Ollama only. Never calls the global endpoint. |
| `global` | OpenAI-compatible API only. Never calls Ollama. |
| `hybrid` | Default. If both endpoints answer `200`, local runs first, redacts confidential data, then global analyses the safe payload. If only one is reachable, that one is used and a warning is added to the response. |

### Availability

`GET /api/models/status` reports each configured endpoint as reachable or not,
based on a lightweight request (Ollama `/api/tags`, global `/models` or a
`200` on the base URL). UI shows both statuses before a check.

### Adaptive confidentiality

Levels: `off`, `balanced`, `strict`, selectable per request and via config.

- `off`: no redaction.
- `balanced`: deterministic patterns (INN, FIO, phone, address, bank/payment
  requisites) are masked; local model also masks contextual items (amounts,
  commercial terms, personal data).
- `strict`: same as balanced plus whole fragments containing any sensitive
  marker are dropped before the global call.

The local model returns the safe text and a list of redaction categories. Only
that safe text is sent to the global model. The result records
`privacy: {redacted_count, categories, dropped_fragments, mode}` and never
includes the original sensitive values in logs.

### Configuration precedence

`.env` / `config/models.json` provide defaults; per-request values from the UI
override them. Environment variables:

| Variable | Meaning |
|---|---|
| `PRECHECK_MODEL_MODE` | `local` \| `global` \| `hybrid` (default `hybrid`) |
| `PRECHECK_PRIVACY_LEVEL` | `off` \| `balanced` \| `strict` (default `balanced`) |
| `PRECHECK_LOCAL_BASE_URL` | Ollama OpenAI-compatible base URL |
| `PRECHECK_LOCAL_MODEL` | Ollama model name |
| `PRECHECK_MODEL_API_KEY` | Global API key (empty = global unavailable) |
| `PRECHECK_MODEL_BASE_URL` | Global base URL |
| `PRECHECK_MODEL_NAME` | Global model name |

## 4. API keys

- Keys can be written in `.env` or `config/models.json` (both gitignored).
- UI has password fields masked by default with a show/hide toggle.
- A key typed into the UI lives only in browser memory and is sent with the
  request; it is never written to disk and never logged.
- Server-side error messages already strip `Bearer ...`; the same rule applies
  to every model call.

## 5. Response contract additions

Every `POST /api/checks` response additionally carries:

- `mode`: `demo` | `local` | `global` | `hybrid`
- `models`: which endpoints were actually called
- `privacy`: redaction summary described above
- `warnings`: includes fallback notices when only one endpoint was reachable

Existing `findings`, `documents`, `pages`, `notes`, `gaps` fields keep their
current shape.

## 6. Spelling check mode (phase 2)

- Accepts a document plus three reference tables: toponyms, organisations,
  FIO + position. Tables are uploaded as CSV/JSON through the same service.
- Returns a list of issues: `{start, end, original, suggestion, kind, source}`
  where `kind` is `spelling | toponym | organisation | fio_position`.
- **The source text is never modified.** The UI highlights spans and shows the
  suggested variant next to the original.
- Evaluation uses recall, precision, F1 and median time per page over three
  runs; results are computed from the returned spans against the labelled set.
- Uses the same model router: local model proposes corrections, global model is
  only used when both endpoints are reachable and the privacy pass succeeds.

## 7. Testing

- Unit tests for mode resolution, fallback behaviour, redaction patterns and
  key masking.
- Contract tests for `/api/models/status` and the extended check response.
- Cross-platform verification: `docker compose config`, `npm run build`, backend
  tests inside the image; Windows script is syntax-checked and documented.
- Phase 2 tests use synthetic letters and small reference tables until the
  labelled 140-letter dataset is provided.

## 8. Out of scope

- No automatic verdicts on procurement applications.
- No secret scanning or unrelated security work.
- No writing UI-entered keys to disk (user chose memory-only).
