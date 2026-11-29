import io

import pytesseract
from PIL import Image

from conftest import Scanned, requires_tesseract
from services import ocr_service, pdf_loader


def _blank_png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (10, 10), "white").save(buf, format="PNG")
    return buf.getvalue()


def test_tesseract_cmd_from_env(monkeypatch):
    monkeypatch.setenv("TESSERACT_CMD", "/custom/tesseract")
    monkeypatch.setattr(pytesseract.pytesseract, "tesseract_cmd", "tesseract")
    monkeypatch.setattr(pytesseract, "image_to_string", lambda img: "  hello  ")
    assert ocr_service.extract_text_from_image(_blank_png()) == "hello"
    assert pytesseract.pytesseract.tesseract_cmd == "/custom/tesseract"


def test_tesseract_cmd_untouched_without_env(monkeypatch):
    monkeypatch.delenv("TESSERACT_CMD", raising=False)
    monkeypatch.setattr(pytesseract.pytesseract, "tesseract_cmd", "tesseract")
    monkeypatch.setattr(pytesseract, "image_to_string", lambda img: "x")
    ocr_service.extract_text_from_image(_blank_png())
    assert pytesseract.pytesseract.tesseract_cmd == "tesseract"


def test_text_pages_are_extracted_in_order(pdf_builder):
    pdf = pdf_builder(["CLAIM FORM page", "ITEMIZED BILL page", "DISCHARGE SUMMARY page"])
    pages = pdf_loader.extract_pages_from_pdf(pdf)
    assert [p["page_number"] for p in pages] == [0, 1, 2]
    assert "CLAIM FORM" in pages[0]["text"]
    assert "DISCHARGE SUMMARY" in pages[2]["text"]


def test_image_only_page_falls_back_to_ocr(pdf_builder, monkeypatch):
    seen = []

    def fake_ocr(image_bytes):
        seen.append(image_bytes)
        return "ocr text"

    monkeypatch.setattr(pdf_loader, "extract_text_from_image", fake_ocr)
    pdf = pdf_builder(["has a text layer", Scanned("SCANNED")])
    pages = pdf_loader.extract_pages_from_pdf(pdf)
    assert len(seen) == 1, "OCR should run only for the page without a text layer"
    assert seen[0][:8] == b"\x89PNG\r\n\x1a\n"
    assert pages[1] == {"page_number": 1, "text": "ocr text"}


@requires_tesseract
def test_real_ocr_on_scanned_page(pdf_builder):
    pdf = pdf_builder([Scanned("DISCHARGE SUMMARY")])
    pages = pdf_loader.extract_pages_from_pdf(pdf)
    assert "DISCHARGE" in pages[0]["text"].upper()
