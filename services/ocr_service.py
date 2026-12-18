from PIL import Image
import pytesseract
import io

from services.config import get_settings


def extract_text_from_image(image_bytes: bytes) -> str:
    # TESSERACT_CMD points at the binary when it is not on PATH
    # (e.g. C:\Program Files\Tesseract-OCR\tesseract.exe on Windows).
    tesseract_cmd = get_settings().tesseract_cmd
    if tesseract_cmd:
        pytesseract.pytesseract.tesseract_cmd = tesseract_cmd

    image = Image.open(io.BytesIO(image_bytes))
    text = pytesseract.image_to_string(image)
    return text.strip()
