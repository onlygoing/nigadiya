"""Optional HTTP interface. The core works without a web service."""

from __future__ import annotations

import tempfile
from pathlib import Path

from fastapi import FastAPI, File, UploadFile
from fastapi.responses import PlainTextResponse

from .export import to_json, to_markdown
from .service import run_check

app = FastAPI(title="Procurement pre-check", version="0.1.0")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


async def _check(criteria: UploadFile, files: list[UploadFile], output: str) -> str:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        criteria_path = root / "criteria.json"
        criteria_path.write_bytes(await criteria.read())
        package = root / "package"
        package.mkdir()
        for upload in files:
            name = Path(upload.filename or "document.txt").name
            (package / name).write_bytes(await upload.read())
        report = run_check(criteria_path, package)
        return to_markdown(report) if output == "markdown" else to_json(report)


@app.post("/check")
async def check(criteria: UploadFile = File(...), files: list[UploadFile] = File(...)) -> dict:
    import json

    return json.loads(await _check(criteria, files, "json"))


@app.post("/export", response_class=PlainTextResponse)
async def export(criteria: UploadFile = File(...), files: list[UploadFile] = File(...)) -> str:
    return await _check(criteria, files, "markdown")
