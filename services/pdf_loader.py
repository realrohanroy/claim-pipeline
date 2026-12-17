import logging

import pymupdf as fitz

from services.config import get_settings
from services.errors import OCRError, PDFReadError, error_record
from services.ocr_service import extract_text_from_image

logger = logging.getLogger(__name__)

# An image covering at least this share of the page is treated as the scan itself.
FULL_PAGE_SHARE = 0.8


def _scan_image_bytes(doc, page) -> bytes:
    """Bytes of the image to OCR for a page with no text layer.

    A scanned page is usually one full-page image. OCR that image at its own
    resolution: rendering the page instead resamples it, and at PyMuPDF's
    default 72 dpi the text becomes unreadable. Anything else (several images,
    vector drawings) is rendered at OCR_DPI.
    """
    images = page.get_images(full=True)
    if len(images) == 1:
        xref = images[0][0]
        rects = page.get_image_rects(xref)
        if rects and rects[0].get_area() >= FULL_PAGE_SHARE * page.rect.get_area():
            extracted = doc.extract_image(xref)
            if extracted and extracted.get("image"):
                return extracted["image"]
    return page.get_pixmap(dpi=get_settings().ocr_dpi).tobytes("png")


def extract_pages_from_pdf(file_bytes: bytes, errors: list | None = None, max_pages: int | None = None):
    """Text of every page; pages without a text layer are OCRed.

    Raises PDFReadError if the bytes are not a readable PDF with at least one
    page, or (code too_many_pages) if it has more than max_pages pages. If OCR fails on a page, that page gets empty text and the failure is
    appended to `errors` when given.
    """
    try:
        doc = fitz.open(stream=file_bytes, filetype="pdf")
    except Exception as exc:
        raise PDFReadError(f"not a readable PDF ({type(exc).__name__})", stage="pdf_loader") from exc
    if doc.page_count == 0:
        raise PDFReadError("PDF has no pages", stage="pdf_loader")
    if max_pages is not None and doc.page_count > max_pages:
        raise PDFReadError(f"PDF has {doc.page_count} pages; the limit is {max_pages}",
                           stage="pdf_loader", code="too_many_pages")

    pages = []
    for i, page in enumerate(doc):
        text = page.get_text().strip()
        if not text:  # no text layer: a scan or a picture of a page
            try:
                text = extract_text_from_image(_scan_image_bytes(doc, page))
            except Exception as exc:
                err = OCRError(f"OCR failed ({type(exc).__name__})", stage="ocr")
                logger.warning("ocr failed", extra={"page": i, "error_type": type(exc).__name__})
                if errors is not None:
                    errors.append(error_record(err, pages=[i]))
                text = ""
        pages.append({"page_number": i, "text": text})
    return pages
