"""HTTP interface: the async check API plus the original CLI-compatible endpoints."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from fastapi import FastAPI, File, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse

from .checks import create_check, get_check
from .export import to_json, to_markdown
from .service import run_check

app = FastAPI(title="Procurement pre-check", version="0.2.0")

# Local demo page is opened from file:// (origin "null"); allow it for development.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/checks")
async def post_check(
    files: list[UploadFile] = File(...),
    criteria: UploadFile | None = File(None),
) -> dict:
    uploads = [
        (Path(upload.filename or "document.txt").name, await upload.read())
        for upload in files
    ]
    criteria_bytes = await criteria.read() if criteria is not None else None
    return create_check(uploads, criteria_bytes)


@app.get("/api/checks/{check_id}")
def read_check(check_id: str) -> dict:
    result = get_check(check_id)
    if result is None:
        return JSONResponse(
            status_code=404, content={"error": f"Check {check_id} not found"}
        )
    return result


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
    return json.loads(await _check(criteria, files, "json"))


@app.post("/export", response_class=PlainTextResponse)
async def export(criteria: UploadFile = File(...), files: list[UploadFile] = File(...)) -> str:
    return await _check(criteria, files, "markdown")
