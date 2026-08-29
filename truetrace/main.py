from __future__ import annotations

import tempfile
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response, StreamingResponse
from starlette.background import BackgroundTask
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from .config import PROJECT_ROOT, settings
from .bundles import export_case_bundle, latest_receipt, trust_store
from .database import initialize_database
from .reporting import build_case_report
from .services import (
    append_custody_event,
    collect_evidence,
    create_case,
    evidence_path,
    get_case,
    get_evidence,
    list_actors,
    list_actor_keys,
    list_cases,
    list_sync_queue,
    reset_demo_data,
    revoke_actor_key,
    rotate_actor_key,
    safe_case_view,
    safe_evidence_view,
    seed_demo,
    synchronize_pending,
    verify_evidence,
)
from .storage import decrypted_chunks


@asynccontextmanager
async def lifespan(_: FastAPI):
    initialize_database()
    seed_demo()
    yield


app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=PROJECT_ROOT / "static"), name="static")
templates = Jinja2Templates(directory=PROJECT_ROOT / "templates")


class CaseCreate(BaseModel):
    title: str = Field(min_length=3, max_length=160)
    summary: str = Field(min_length=3, max_length=600)
    actor_id: str = "collector-ade"


class CustodyCreate(BaseModel):
    action: str = Field(pattern="^(transferred|viewed|exported|reviewed)$")
    actor_id: str
    notes: str = Field(min_length=3, max_length=500)


class KeyChange(BaseModel):
    reason: str = Field(min_length=3, max_length=240)


@app.get("/", response_class=HTMLResponse)
def dashboard(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={"app_name": settings.app_name, "demo_mode": settings.demo_mode},
    )


@app.get("/health")
def health():
    return {"status": "ok", "service": settings.app_name}


@app.get("/api/actors")
def actors_api():
    return list_actors()


@app.get("/api/actors/{actor_id}/keys")
def actor_keys_api(actor_id: str):
    return list_actor_keys(actor_id)


@app.post("/api/actors/{actor_id}/keys/rotate")
def rotate_key_api(actor_id: str, payload: KeyChange):
    try:
        return rotate_actor_key(actor_id, payload.reason)
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@app.post("/api/actors/{actor_id}/keys/{key_id}/revoke")
def revoke_key_api(actor_id: str, key_id: str, payload: KeyChange):
    try:
        return revoke_actor_key(actor_id, key_id, payload.reason)
    except ValueError as error:
        raise HTTPException(404, str(error)) from error


@app.get("/api/cases")
def cases_api():
    return list_cases()


@app.get("/api/sync-queue")
def sync_queue_api():
    return list_sync_queue()


@app.post("/api/sync")
def synchronize_api():
    return synchronize_pending()


@app.post("/api/cases", status_code=201)
def create_case_api(payload: CaseCreate):
    return create_case(payload.title, payload.summary, payload.actor_id)


@app.get("/api/cases/{case_id}")
def case_api(case_id: str, actor_id: str = "analyst-zainab"):
    case = get_case(case_id)
    if not case:
        raise HTTPException(404, "Case not found")
    actor = next((item for item in list_actors() if item["id"] == actor_id), None)
    return safe_case_view(case, panel_view=bool(actor and "reviewer" in actor["role"].lower()))


@app.post("/api/cases/{case_id}/evidence", status_code=201)
async def collect_evidence_api(
    case_id: str,
    file: UploadFile = File(...),
    collector_id: str = Form("collector-ade"),
    source_note: str = Form(...),
    public_label: str = Form(...),
    sensitivity: str = Form("restricted"),
    captured_offline: bool = Form(False),
):
    if not get_case(case_id):
        raise HTTPException(404, "Case not found")
    try:
        file.file.seek(0)
        collected = collect_evidence(
            case_id,
            file.file,
            file.filename or "evidence.bin",
            file.content_type or "application/octet-stream",
            collector_id,
            source_note,
            public_label,
            sensitivity,
            captured_offline,
        )
        return safe_evidence_view(collected)
    except ValueError as error:
        raise HTTPException(400, str(error)) from error
    finally:
        await file.close()


@app.get("/api/evidence/{evidence_id}/download")
def download_evidence(evidence_id: str, actor_id: str = "analyst-zainab"):
    evidence = get_evidence(evidence_id)
    if not evidence:
        raise HTTPException(404, "Evidence not found")
    actor = next((item for item in list_actors() if item["id"] == actor_id), None)
    if not actor or "reviewer" in actor["role"].lower():
        raise HTTPException(403, "This role may inspect metadata and reports, but not raw evidence")
    return StreamingResponse(
        decrypted_chunks(
            evidence_path(evidence),
            evidence["id"],
            evidence["wrapped_data_key"],
            evidence["key_wrap_nonce"],
        ),
        media_type=evidence["media_type"],
        headers={"Content-Disposition": f'attachment; filename="{evidence["original_filename"]}"'},
    )


@app.post("/api/evidence/{evidence_id}/verify")
async def verify_evidence_api(
    evidence_id: str,
    actor_id: str = Form("analyst-zainab"),
    comparison_file: UploadFile | None = File(None),
):
    if not get_evidence(evidence_id):
        raise HTTPException(404, "Evidence not found")
    temporary_path: Path | None = None
    try:
        if comparison_file:
            suffix = Path(comparison_file.filename or "comparison.bin").suffix
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as temporary:
                temporary_path = Path(temporary.name)
                while block := await comparison_file.read(1024 * 1024):
                    temporary.write(block)
        return verify_evidence(evidence_id, temporary_path, actor_id)
    finally:
        if comparison_file:
            await comparison_file.close()
        if temporary_path:
            temporary_path.unlink(missing_ok=True)


@app.post("/api/evidence/{evidence_id}/custody", status_code=201)
def custody_api(evidence_id: str, payload: CustodyCreate):
    try:
        return append_custody_event(evidence_id, payload.action, payload.actor_id, payload.notes)
    except ValueError as error:
        raise HTTPException(404, str(error)) from error


@app.get("/api/cases/{case_id}/report.pdf")
def report_api(case_id: str):
    try:
        report = build_case_report(case_id)
    except ValueError as error:
        raise HTTPException(404, str(error)) from error
    reference = get_case(case_id)["reference"]
    return Response(
        report,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{reference}-integrity-report.pdf"'},
    )


@app.get("/api/cases/{case_id}/bundle.zip")
def bundle_api(case_id: str, actor_id: str = "analyst-zainab"):
    actor = next((item for item in list_actors() if item["id"] == actor_id), None)
    if not actor or "reviewer" in actor["role"].lower():
        raise HTTPException(403, "Only an authorized evidence handler may export evidence contents")
    try:
        bundle = export_case_bundle(case_id)
    except ValueError as error:
        raise HTTPException(400, str(error)) from error
    reference = get_case(case_id)["reference"]
    return FileResponse(
        bundle,
        media_type="application/zip",
        filename=f"{reference}-evidence-bundle.zip",
        background=BackgroundTask(bundle.unlink, missing_ok=True),
    )


@app.get("/api/trust-store.json")
def trust_store_api():
    return trust_store()


@app.get("/api/cases/{case_id}/checkpoint-receipt.json")
def receipt_api(case_id: str):
    try:
        return latest_receipt(case_id)
    except ValueError as error:
        raise HTTPException(404, str(error)) from error


@app.post("/api/demo/reset")
def reset_demo_api():
    if not settings.demo_mode:
        raise HTTPException(403, "Demo reset is disabled")
    return JSONResponse({"case_id": reset_demo_data(), "status": "reset"})
