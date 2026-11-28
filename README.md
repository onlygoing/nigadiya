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

## Run

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m app.cli --criteria data/examples/criteria-demo-01.json \
  --package data/examples/DEMO-SET-01 \
  --json report.json --markdown report.md
```

Optional HTTP interface:

```bash
uvicorn app.main:app --reload
# POST /check  (multipart: criteria + files) -> JSON report
# POST /export (multipart: criteria + files) -> Markdown report
```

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

## Tests

```bash
pytest -q
```

The example package is fully synthetic. No real documents, personal data or
secrets are stored in this repository.
