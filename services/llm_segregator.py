import logging

from services import llm
from services.config import get_settings
from services.errors import LLMResponseError, error_record
from services.text import excerpt as _page_excerpt

logger = logging.getLogger(__name__)

CATEGORIES = [
    "claim_forms",
    "cheque_or_bank_details",
    "identity_document",
    "itemized_bill",
    "discharge_summary",
    "prescription",
    "investigation_report",
    "cash_receipt",
    "other"
]

PROMPT = """
You are a medical document classification system.

Below are {n} pages from a health insurance claim, numbered 1 to {n}.
Classify EACH page into ONE category:

- claim_forms: an insurance claim or reimbursement form filled in by the insured
- cheque_or_bank_details: a cheque, cancelled cheque or bank account details for payment
- identity_document: a card that identifies the patient, including government ID cards and health insurance member cards or e-cards
- itemized_bill: a hospital bill listing individual charges
- discharge_summary: the hospital's summary of an admission, written at discharge
- prescription: a doctor's prescription for medicines
- investigation_report: lab or imaging test results
- cash_receipt: a receipt acknowledging a payment
- other: anything else (letters, notices, blank pages, price lists)

Rules:
- Return exactly {n} categories, one per page, in page order
- Use only the category names above

Return ONLY JSON in this format:
{{"categories": ["<category of page 1>", "<category of page 2>", ...]}}

Pages:
{input_text}
"""


def _classify_batch(batch: list, token_budget: int) -> dict:
    """Classify one batch; returns {category: [page numbers]} for pages in this batch only.

    The model returns one category per page in order, and pages are matched
    by position. Asking it to repeat page numbers was unreliable: it sometimes
    counted from 1, and those pages were lost.
    """
    n = len(batch)
    input_text = "".join(
        f"\n--- Page {k} of {n} ---\n{_page_excerpt(page['text'], token_budget)}\n"
        for k, page in enumerate(batch, 1)
    )
    result = llm.chat_json(PROMPT.format(n=n, input_text=input_text), name="segregator")
    numbers = [page["page_number"] for page in batch]
    categories = result.get("categories")
    if not isinstance(categories, list) or len(categories) != n:
        got = len(categories) if isinstance(categories, list) else "no"
        raise LLMResponseError(f"expected {n} categories, got {got}", stage="segregator")

    out = {}
    for number, category in zip(numbers, categories):
        if category not in CATEGORIES:
            logger.warning("unknown category", extra={"page": number})
            continue  # falls through to "other"
        out.setdefault(category, []).append(number)
    return out


def llm_segregator(pages: list, errors: list | None = None) -> dict:
    """Classify every page, in batches, into one of CATEGORIES.

    A batch whose reply is unusable goes to "other" and, when `errors` is
    given, is recorded there; pages the model skips also go to "other", so no
    page silently disappears. A failed provider call (LLMCallError) is raised:
    without a classification nothing else can run.
    """
    settings = get_settings()
    classification = {key: [] for key in CATEGORIES}
    size = max(1, settings.segregator_batch_pages)

    for start in range(0, len(pages), size):
        batch = pages[start:start + size]
        try:
            batch_result = _classify_batch(batch, settings.segregator_page_tokens)
        except LLMResponseError as exc:
            numbers = [p["page_number"] for p in batch]
            logger.warning("segregator batch unusable", extra={"pages": numbers, "error_code": exc.code})
            if errors is not None:
                errors.append(error_record(exc, pages=numbers))
            continue
        for category, numbers in batch_result.items():
            classification[category].extend(numbers)

    classified = {n for numbers in classification.values() for n in numbers}
    missing = [page["page_number"] for page in pages if page["page_number"] not in classified]
    classification["other"].extend(missing)
    return classification
