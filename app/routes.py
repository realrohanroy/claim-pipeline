from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from graph.workflow import build_graph
from services.errors import LLMCallError, PDFReadError, error_record
from services.pdf_loader import extract_pages_from_pdf

router = APIRouter()

graph = build_graph()  # compiled once, reused by every request


@router.post("/api/process")
def process_claim(claim_id: str = Form(...), file: UploadFile = File(...)):
    """Classify and extract a claim PDF.

    A plain `def`: FastAPI runs it in a worker thread, so OCR and LLM calls do
    not block the event loop. Returns the aggregator's result (no page text).
    """
    errors: list = []
    try:
        pages = extract_pages_from_pdf(file.file.read(), errors)
        state = graph.invoke({"claim_id": claim_id, "pages": pages, "errors": errors})
    except PDFReadError as exc:
        raise HTTPException(status_code=400, detail=error_record(exc)) from exc
    except LLMCallError as exc:
        raise HTTPException(status_code=502, detail=error_record(exc)) from exc
    return state["result"]
