# Procurement pre-check assistant

A traceable preliminary check of a procurement document package. It extracts facts
from documents, links every fact to a page and fragment, links facts to criteria,
and produces a confirmation matrix, a gap list and a calculation where every value
can be traced back to its source. It never issues a verdict: an authorised
specialist makes the decision.

Hard rules:

- A fact without a source (`document`, `page`, `fragment`) is not a confirmation.
- Criteria and formulas are data, not code. Change the criteria file, not the program.
- Formulas use a small whitelist (`+ - * /`, parentheses, numbers, named roles).
  No `eval` of arbitrary code; division by zero or a missing input gives `unknown`.
- A contradiction keeps both values with both sources. No "most likely" choice.
- A source quote is shown only if it is actually found in the uploaded document.

## Run

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Command line check (core works without a web service):

```bash
python -m app.cli --criteria data/examples/criteria-demo-01.json \
  --package data/examples/DEMO-SET-01 \
  --json report.json --markdown report.md
```

HTTP service:

```bash
uvicorn app.main:app --reload
# GET  /health                 -> {"status": "ok"}
# POST /api/checks             -> {"check_id", "status", "error?"}
# GET  /api/checks/{check_id}  -> full result with findings and verified quotes
```

### HTTP API in brief

`POST /api/checks` accepts multipart form data: a repeatable `files` field and an
optional `criteria` file part with a JSON criteria set. `GET /api/checks/{check_id}`
returns `status`, `mode`, `model_called`, `findings`, `documents`, `warnings`,
`notes`, `gaps`, `error` and `criteria_set_id`. An unknown id returns `404`.

Example with the synthetic demo package (no real procurements):

```bash
curl -s -X POST "http://127.0.0.1:8000/api/checks" \
  -F "files=@data/examples/TERM-DEMO-01/contract.txt" \
  -F "files=@data/examples/TERM-DEMO-01/spec.txt"

curl -s "http://127.0.0.1:8000/api/checks/CHECK_ID_FROM_FIRST_RESPONSE"
# В демо-режиме этот набор даёт F-DEMO-01 с двумя проверенными цитатами;
# полный пример ответа — data/examples/TERM-DEMO-01/finding-example.json.
```

Full field-by-field contract, statuses and error cases: [docs/api.md](docs/api.md).

### Model configuration (optional)

| Variable | Meaning |
|---|---|
| `PRECHECK_MODEL_API_KEY` | Model API key. If unset or empty, the service runs in demo mode. |
| `PRECHECK_MODEL_BASE_URL` | Base URL of the model API. |
| `PRECHECK_MODEL_NAME` | Model name to request. |

Without a key the result has `mode: "demo"` and `model_called: false`; with a
configured model the result has `mode: "model"` and `model_called: true`. Quotes
from any source are verified against the uploaded text before being returned.
Never commit keys or paste them into documents.

Supported formats: `.txt`, `.md`, `.docx`, `.xlsx`, `.pdf`. An unsupported file
fails the check and the error names the file.

### Local demo page

Open [web/index.html](web/index.html) in a browser, point it at
`http://127.0.0.1:8000`, upload files, optionally paste criteria JSON, and read
the findings with their source quotes. It uses no CDN and stores no secrets.
The development server enables permissive CORS for the local demo; restrict
origins before any public deployment. See [docs/handoff.md](docs/handoff.md).

## Criteria and formulas

See [data/examples/criteria-demo-01.json](data/examples/criteria-demo-01.json)
and `docs/criteria-schema.md` in the integration branch. A criterion contains an
`id`, a human-readable `title`, a `unit`, a list of `evidence` roles with allowed
`document_types`, and either a `rule` or a `formula`. Each evidence role may set
its own `unit` (defaults to the criterion unit) and `min_count`.

Supported units: `RUB`, `pcs`, `day`, `count`, `ratio`.
Recognised document types (from file name or `manifest.json`): `contract`, `act`,
`protocol`, `invoice`, `waybill`, `other`.

Supported formats: `.txt`, `.md`, `.docx`, `.xlsx`, `.pdf`. Page breaks come from
`\f` in text/PDF, `--- page N ---` markers, or spreadsheet sheets. A package may
also contain `manifest.json` with entries `{"file", "id", "type"}`.

## Report statuses

`confirmed`, `partial`, `missing`, `conflict` describe only the state of evidence.
The separate `rule_result` (`pass`, `fail`, `unknown`, `not_evaluated`) is
informational and is not a decision about the application.

The HTTP result has its own statuses: `completed` means the check finished and
the result can be read; `failed` means it did not finish and `error` explains why.
`demo`/`model` describe how findings were produced. None of them is a verdict.

## Documentation

- [API contract](docs/api.md) — every endpoint, status and field.
- [Handoff to the owner](docs/handoff.md) — run, verify, PR description, limits.
- [Criteria schema](docs/criteria-schema.md) — criteria-as-data and formula DSL.
- [Evaluation](docs/evaluation.md) — synthetic evidence expectations.

## Tests

```bash
pytest -q
```

The example package is fully synthetic. No real documents, personal data or
secrets are stored in this repository; no real EIS links are provided.
