import re
import shutil

import pytesseract
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse

from graph.workflow import build_graph
from services.auth import auth_disabled, configured_keys, require_api_key
from services.config import get_settings
from services.errors import LLMCallError, PDFReadError, error_record
from services.pdf_loader import extract_pages_from_pdf
from services.request_context import request_id

router = APIRouter()

graph = build_graph()  # compiled once, reused by every request

CLAIM_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def _reject(status: int, code: str, message: str):
    raise HTTPException(status_code=status, detail={"stage": "upload", "code": code, "message": message})


def _read_upload(file: UploadFile) -> bytes:
    """The uploaded bytes, refused early if too big or not a PDF.

    Reads at most one byte past the limit, so an oversized upload is never held
    in memory whole. The check is on the bytes (the %PDF- header), not on the
    client's content type or file name.
    """
    limit = int(get_settings().max_upload_mb * 1024 * 1024)
    data = file.file.read(limit + 1)
    if len(data) > limit:
        _reject(413, "file_too_large", f"file is larger than {get_settings().max_upload_mb:g} MB")
    if not data:
        _reject(400, "empty_file", "file is empty")
    if not data[:1024].lstrip().startswith(b"%PDF-"):
        _reject(415, "not_a_pdf", "file is not a PDF")
    return data


@router.post("/api/process", dependencies=[Depends(require_api_key)])
def process_claim(claim_id: str = Form(...), file: UploadFile = File(...)):
    """Classify and extract a claim PDF.

    A plain `def`: FastAPI runs it in a worker thread, so OCR and LLM calls do
    not block the event loop. Returns the aggregator's result (no page text).
    """
    if not CLAIM_ID.match(claim_id):
        _reject(422, "bad_claim_id", "claim_id must be 1-64 letters, digits, '.', '_' or '-'")
    data = _read_upload(file)
    errors: list = []
    try:
        pages = extract_pages_from_pdf(data, errors, max_pages=get_settings().max_pages)
        state = graph.invoke({"claim_id": claim_id, "pages": pages, "errors": errors},
                             config={"run_name": "process_claim", "metadata": {"request_id": request_id.get()}})
    except PDFReadError as exc:
        status = 413 if exc.code == "too_many_pages" else 400
        raise HTTPException(status_code=status, detail=error_record(exc)) from exc
    except LLMCallError as exc:
        raise HTTPException(status_code=502, detail=error_record(exc)) from exc
    return state["result"]


@router.get("/health")
def health():
    """Liveness: the process is up and serving. Makes no external calls."""
    return {"status": "ok"}


@router.get("/ready")
def ready():
    """Readiness: what a claim needs is in place (OCR binary, an LLM key, client API keys). Does not call the LLM."""
    settings = get_settings()
    tesseract = settings.tesseract_cmd or pytesseract.pytesseract.tesseract_cmd
    checks = {
        "tesseract": bool(shutil.which(tesseract)),
        "llm_api_key": settings.llm_api_key is not None,
        "api_keys": bool(configured_keys()) or auth_disabled(),
    }
    ok = all(checks.values())
    return JSONResponse(status_code=200 if ok else 503, content={"status": "ready" if ok else "not_ready", "checks": checks})
