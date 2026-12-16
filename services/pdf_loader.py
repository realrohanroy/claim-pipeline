import pymupdf as fitz

from services.config import get_settings
from services.ocr_service import extract_text_from_image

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


def extract_pages_from_pdf(file_bytes: bytes):
    doc = fitz.open(stream=file_bytes, filetype="pdf")
    pages = []
    for i, page in enumerate(doc):
        text = page.get_text().strip()
        if not text:  # no text layer: a scan or a picture of a page
            text = extract_text_from_image(_scan_image_bytes(doc, page))
        pages.append({"page_number": i, "text": text})
    return pages
