"""Output contracts for the pipeline's agents.

These are strict on purpose (extra keys forbidden): the eval suite reports how
often raw LLM output passes them on the first try, and the pipeline will
validate against them with repair retries in a later milestone.
Amounts accept numbers or plain numeric strings; "1,200" or "Rs 500" fail.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

DocType = Literal[
    "claim_forms",
    "cheque_or_bank_details",
    "identity_document",
    "itemized_bill",
    "discharge_summary",
    "prescription",
    "investigation_report",
    "cash_receipt",
    "other",
]
DOC_TYPES: tuple[str, ...] = DocType.__args__


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class IdentityData(_Strict):
    patient_name: str | None = None
    date_of_birth: str | None = None
    policy_number: str | None = None


class DischargeSummary(_Strict):
    diagnosis: str | None = None
    admission_date: str | None = None
    discharge_date: str | None = None
    physician_name: str | None = None


class LineItem(_Strict):
    name: str
    qty: float | None = None
    rate: float | None = None
    amount: float | None = None


class ItemizedBill(_Strict):
    items: list[LineItem] = Field(default_factory=list)
    total_amount: float | None = None


# Maps each extraction agent to the state key it writes and its output model.
AGENT_SCHEMAS = {
    "id": ("id_data", IdentityData),
    "discharge": ("discharge_data", DischargeSummary),
    "bill": ("billing_data", ItemizedBill),
}

# Which page types each agent reads (mirrors graph/workflow.py).
AGENT_PAGE_TYPES = {
    "id": ("identity_document", "claim_forms", "discharge_summary"),
    "discharge": ("discharge_summary",),
    "bill": ("itemized_bill",),
}
