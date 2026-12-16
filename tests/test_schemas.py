import pytest
from pydantic import ValidationError

from app.schemas import DOC_TYPES, IdentityData, ItemizedBill
from services.llm_segregator import CATEGORIES


def test_doc_types_match_segregator_categories():
    assert list(DOC_TYPES) == CATEGORIES


def test_bill_accepts_numeric_strings():
    bill = ItemizedBill.model_validate({"items": [{"name": "Room", "amount": "1200.50"}], "total_amount": 1200.5})
    assert bill.items[0].amount == 1200.5


@pytest.mark.parametrize("payload", [
    {"items": [{"name": "Room", "amount": "1,200"}]},   # thousands separator
    {"items": [{"amount": 10}]},                         # line item without a name
    {"items": [], "total": 5},                           # unknown key
])
def test_bill_rejects_malformed(payload):
    with pytest.raises(ValidationError):
        ItemizedBill.model_validate(payload)


def test_identity_rejects_extra_keys():
    with pytest.raises(ValidationError):
        IdentityData.model_validate({"patient_name": "A", "age": 30})
