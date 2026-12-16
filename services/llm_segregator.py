import json
import logging

from services import llm
from services.config import get_settings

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

# Rough English-text ratio. Good enough for a budget; avoids a tokenizer dependency.
CHARS_PER_TOKEN = 4

PROMPT = """
You are a medical document classification system.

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
- Every page MUST be classified
- Return ONLY JSON
- Do NOT skip any page

Return format:
{{
  "claim_forms": [],
  "cheque_or_bank_details": [],
  "identity_document": [],
  "itemized_bill": [],
  "discharge_summary": [],
  "prescription": [],
  "investigation_report": [],
  "cash_receipt": [],
  "other": []
}}
Return ONLY page numbers as integers (e.g., 0,1,2). Do NOT return "Page 0".
Text:
{input_text}
"""


def _page_excerpt(text: str, token_budget: int) -> str:
    """The start of the page, cut at a word boundary within the budget.

    Titles and headers that identify a document type sit at the top of a page.
    """
    limit = token_budget * CHARS_PER_TOKEN
    if len(text) <= limit:
        return text
    cut = text[:limit]
    return cut[: cut.rfind(" ")] if " " in cut else cut


def _parse(content: str):
    content = content.strip()
    if content.startswith("```"):
        content = content.split("```")[1]
        if content.startswith("json"):
            content = content[4:]
        content = content.strip()
    return json.loads(content)


def _classify_batch(batch: list, token_budget: int) -> dict:
    """Classify one batch; returns {category: [page numbers]} for pages in this batch only."""
    input_text = "".join(
        f"\nPage {page['page_number']}:\n{_page_excerpt(page['text'], token_budget)}\n" for page in batch
    )
    content = llm.chat(PROMPT.format(input_text=input_text), name="segregator")
    try:
        result = _parse(content)
    except json.JSONDecodeError:
        logger.warning("segregator returned invalid JSON for pages %s", [p["page_number"] for p in batch])
        return {}
    if not isinstance(result, dict):
        return {}

    valid = {page["page_number"] for page in batch}
    seen = set()
    out = {}
    for category in CATEGORIES:
        numbers = result.get(category) or []
        for n in numbers if isinstance(numbers, list) else []:
            # Keep only page numbers from this batch, each in one category (first wins).
            if isinstance(n, int) and not isinstance(n, bool) and n in valid and n not in seen:
                out.setdefault(category, []).append(n)
                seen.add(n)
    return out


def llm_segregator(pages: list) -> dict:
    """Classify every page, in batches, into one of CATEGORIES.

    Pages the model skips, or pages from a batch whose reply cannot be parsed,
    go to "other" so no page silently disappears.
    """
    settings = get_settings()
    classification = {key: [] for key in CATEGORIES}
    size = max(1, settings.segregator_batch_pages)

    for start in range(0, len(pages), size):
        batch_result = _classify_batch(pages[start:start + size], settings.segregator_page_tokens)
        for category, numbers in batch_result.items():
            classification[category].extend(numbers)

    classified = {n for numbers in classification.values() for n in numbers}
    missing = [page["page_number"] for page in pages if page["page_number"] not in classified]
    classification["other"].extend(missing)
    return classification
