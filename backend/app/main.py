"""HTTP interface: the async check API plus the original CLI-compatible endpoints."""

from __future__ import annotations

import asyncio
import json
import os
import tempfile
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse

from . import chat, prompt_assets, spellcheck, storage
from .checks import DISCLAIMER, create_check, get_check
from .export import to_json, to_markdown
from .model_config import ModelConfig
from .model_router import ModelRouter
from .service import run_check

app = FastAPI(title="Procurement pre-check", version="0.2.0")

def _cors_origins() -> list[str]:
    """Explicit local origins; override with PRECHECK_CORS_ORIGINS if needed."""
    configured = os.getenv("PRECHECK_CORS_ORIGINS", "").strip()
    if configured:
        return [origin.strip() for origin in configured.split(",") if origin.strip()]
    return [
        "http://127.0.0.1:8000",
        "http://localhost:8000",
        "http://127.0.0.1:8080",
        "http://localhost:8080",
        "http://127.0.0.1:5173",
        "http://localhost:5173",
        "null",
    ]


app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins(),
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/health")
def api_health() -> dict[str, str]:
    """Same-origin health check through the frontend proxy."""
    return health()


@app.get("/api/models/status")
def models_status() -> dict[str, bool | str]:
    """Reachability of the local and global endpoints from the backend."""
    config = ModelConfig.from_env()
    status = asyncio.run(ModelRouter(config).status())
    return {**status, "local_model": config.local.model}


@app.get("/api/prompts")
def prompts_list() -> list[dict]:
    """Ready-made system prompts grouped by professional role."""
    return prompt_assets.load_assets()


@app.get("/api/prompts/{prompt_id}")
def prompt_detail(prompt_id: str) -> dict:
    """Return one ready-made system prompt."""
    asset = prompt_assets.get_asset(prompt_id)
    if asset is None:
        from fastapi import HTTPException

        raise HTTPException(status_code=404, detail="prompt asset not found")
    return asset


@app.get("/api/chat")
def chat_list() -> list[dict]:
    """Messages in the shared buyer-supplier thread."""
    return chat.list_messages()


@app.post("/api/chat/text")
def chat_send_text(payload: dict) -> dict:
    """Post a short text message as one of the two roles."""
    try:
        return chat.add_text(str(payload.get("sender_role", "")), str(payload.get("text", "")))
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@app.post("/api/chat/contract")
def chat_send_contract(
    sender_role: str = Form(...),
    text: str = Form(""),
    file: UploadFile = File(...),
) -> dict:
    """Attach a contract file to the shared thread."""
    try:
        return chat.add_contract(
            sender_role, text, file.filename or "contract", file.file.read()
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@app.get("/api/chat/contract/{message_id}")
def chat_download_contract(message_id: str):
    """Download an attached contract by its message id."""
    path = chat.contract_path(message_id)
    if path is None:
        raise HTTPException(status_code=404, detail="contract not found")
    return FileResponse(path, filename=path.name.split("-", 1)[-1])


@app.post("/api/spellcheck")
def spellcheck_text(payload: dict) -> dict:
    """Return issue spans without changing the supplied text."""
    text = str(payload.get("text", ""))
    rules = (
        spellcheck.rules_from_payload(payload["tables"])
        if payload.get("tables")
        else spellcheck.load_rules()
    )
    return {
        "issues": spellcheck.find_issues(text, rules),
        "text_unchanged": True,
        "disclaimer": DISCLAIMER,
    }


@app.get("/api/spellcheck/evaluation")
def spellcheck_evaluation() -> dict:
    """Metrics on the labelled synthetic set, three runs."""
    return spellcheck.evaluate_builtin()


@app.get("/api/checks/{check_id}")
def read_check(check_id: str) -> dict:
    result = get_check(check_id)
    if result is None:
        return JSONResponse(
            status_code=404, content={"error": f"Check {check_id} not found"}
        )
    return result


@app.get("/api/checks/{check_id}/table")
def check_table(check_id: str) -> list[dict]:
    """Specialist-facing table: four columns plus the verified quotes."""
    result = get_check(check_id)
    if result is None:
        return JSONResponse(
            status_code=404, content={"error": f"Check {check_id} not found"}
        )
    rows: list[dict] = []
    for finding in result.get("findings", []):
        rows.append(
            {
                "id": finding.get("id"),
                "kind": finding.get("kind"),
                "fragment": finding.get("fragment", ""),
                "what_is_wrong": finding.get("what_is_wrong", ""),
                "why_it_matters": finding.get("why_it_matters", ""),
                "suggested_fix": finding.get("suggested_fix", ""),
                "sources": [
                    source
                    for source in finding.get("sources", [])
                    if source.get("verified")
                ],
                "regulation": finding.get("regulation"),
            }
        )
    return rows


@app.get("/api/checks/{check_id}/documents/{document_id}")
def source_document(check_id: str, document_id: str, quote: str | None = None) -> dict:
    """Read the extracted pages of one source document, optionally locating a quote."""
    documents = storage.load_pages(check_id)
    document = documents.get(document_id)
    if document is None:
        return JSONResponse(
            status_code=404,
            content={"error": f"Document {document_id} not found in check {check_id}"},
        )
    response: dict = {
        "file_name": document["file_name"],
        "document_type": document["document_type"],
        "pages": document["pages"],
    }
    if quote is not None:
        matches = []
        for page in document["pages"]:
            offset = page["text"].find(quote)
            if offset >= 0:
                start = max(0, offset - 80)
                end = offset + len(quote) + 120
                matches.append(
                    {
                        "page": page["page"],
                        "offset": offset,
                        "snippet": page["text"][start:end],
                    }
                )
        response["matches"] = matches
    return response


async def _run_upload(criteria, files, output: str) -> str:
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


try:
    from fastapi import File, Form, UploadFile

    @app.post("/api/checks")
    def post_check(
        files: list[UploadFile] = File(...),
        criteria: UploadFile | None = File(None),
        procurement_law: Literal["44-ФЗ", "223-ФЗ"] = Form("44-ФЗ"),
        mode: str | None = Form(None),
        privacy_level: str | None = Form(None),
        local_base_url: str | None = Form(None),
        local_model: str | None = Form(None),
        global_api_key: str | None = Form(None),
        global_base_url: str | None = Form(None),
        global_model: str | None = Form(None),
        prompt_asset_id: str | None = Form(None),
        system_prompt: str | None = Form(None),
    ) -> dict:
        uploads = [
            (Path(upload.filename or "document.txt").name, upload.file.read())
            for upload in files
        ]
        criteria_bytes = criteria.file.read() if criteria is not None else None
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
                "prompt_asset_id": prompt_asset_id,
                "system_prompt": system_prompt,
            }.items()
            if value is not None
        }
        # Sync endpoint: FastAPI runs it in a worker thread, so create_check can
        # safely start its own event loop for the model router.
        return create_check(uploads, criteria_bytes, overrides, procurement_law=procurement_law)

    @app.post("/check")
    async def check(criteria: UploadFile = File(...), files: list[UploadFile] = File(...)) -> dict:
        return json.loads(await _run_upload(criteria, files, "json"))

    @app.post("/export", response_class=PlainTextResponse)
    async def export(criteria: UploadFile = File(...), files: list[UploadFile] = File(...)) -> str:
        return await _run_upload(criteria, files, "markdown")

except RuntimeError as exc:  # python-multipart is not installed
    from fastapi import HTTPException

    _UPLOAD_ERROR = f"upload endpoints need python-multipart: {exc}"

    @app.post("/api/checks")
    def post_check_unavailable() -> dict:
        raise HTTPException(status_code=503, detail=_UPLOAD_ERROR)

    @app.post("/check")
    def check_unavailable() -> dict:
        raise HTTPException(status_code=503, detail=_UPLOAD_ERROR)

    @app.post("/export")
    def export_unavailable() -> dict:
        raise HTTPException(status_code=503, detail=_UPLOAD_ERROR)
