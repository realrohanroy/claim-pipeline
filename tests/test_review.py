from datetime import date

import pytest

from services.review import build_review, in_source, parse_date, run_checks

TODAY = date(2026, 12, 16)
BILL = {"items": [{"name": "Room", "qty": 2, "rate": 1500.0, "amount": 3000.0},
                  {"name": "X-ray", "qty": 1, "rate": 600.0, "amount": 600.0}], "total_amount": 3600.0}
DISCHARGE = {"diagnosis": "Acute bronchitis", "admission_date": "25-04-2026", "discharge_date": "28-04-2026",
             "physician_name": "Dr. Ada Example"}
IDENT = {"patient_name": "Jane Testcase", "date_of_birth": "07/05/1960", "policy_number": "TST-1"}
SOURCES = {
    "id": "Patient name: Jane Testcase DOB 07/05/1960 Policy TST-1",
    "discharge_summary": "Diagnosis Acute bronchitis Admitted 25-04-2026 Discharged 28-04-2026 Dr. Ada Example",
    "itemized_bill": "Room 2 1,500.00 3,000.00 X-ray 1 600.00 600.00 Total Rs. 3,600.00",
}


def _status(checks, name):
    return [c["status"] for c in checks if c["name"] == name]


def _review(extracted=None, confidence=None, failed=(), sources=SOURCES):
    extracted = extracted or {"id": IDENT, "discharge_summary": DISCHARGE, "itemized_bill": BILL}
    return build_review(extracted, sources, confidence or {}, list(failed), 0.9, today=TODAY)


def test_consistent_claim_passes_every_check_and_needs_no_review():
    review = _review()
    assert {c["name"]: c["status"] for c in review["checks"]} == {
        "bill_items_sum_to_total": "pass", "bill_line_qty_times_rate": "pass",
        "discharge_not_before_admission": "pass", "birth_before_admission": "pass"}
    assert review["needs_review"] == []


def test_total_that_does_not_match_items_is_flagged():
    bill = dict(BILL, total_amount=4000.0)
    review = _review({"itemized_bill": bill}, sources={"itemized_bill": SOURCES["itemized_bill"] + " 4,000.00"})
    assert _status(review["checks"], "bill_items_sum_to_total") == ["fail"]
    assert review["needs_review"] == [{"field": "itemized_bill.total_amount",
                                       "reasons": ["check_failed:bill_items_sum_to_total"]}]


def test_rounding_within_tolerance_passes():
    checks = run_checks({"itemized_bill": dict(BILL, total_amount=3600.6)}, TODAY)
    assert _status(checks, "bill_items_sum_to_total") == ["pass"]


def test_line_arithmetic_flags_the_line():
    bill = {"items": [{"name": "Room", "qty": 2, "rate": 1500.0, "amount": 3500.0}], "total_amount": 3500.0}
    checks = run_checks({"itemized_bill": bill}, TODAY)
    [fail] = [c for c in checks if c["status"] == "fail"]
    assert fail["name"] == "bill_line_qty_times_rate" and fail["fields"] == ["itemized_bill.items[0]"]


def test_discharge_before_admission_fails():
    dis = dict(DISCHARGE, discharge_date="20-04-2026")
    assert _status(run_checks({"discharge_summary": dis}, TODAY), "discharge_not_before_admission") == ["fail"]


def test_birth_after_admission_fails():
    checks = run_checks({"id": dict(IDENT, date_of_birth="01/01/2027"), "discharge_summary": DISCHARGE}, TODAY)
    assert _status(checks, "birth_before_admission") == ["fail"]


def test_missing_inputs_skip_checks():
    checks = run_checks({}, TODAY)
    assert {c["status"] for c in checks} == {"skipped"}


def test_value_not_in_source_is_flagged():
    review = _review({"id": dict(IDENT, policy_number="IP606180")})
    assert {"field": "id.policy_number", "reasons": ["not_in_source"]} in review["needs_review"]


def test_low_confidence_is_flagged_and_reported():
    review = _review({"id": IDENT}, confidence={"id": {"patient_name": 0.42, "policy_number": 0.99}})
    assert review["needs_review"] == [{"field": "id.patient_name", "reasons": ["low_confidence"]}]
    assert review["confidence"] == {"id.patient_name": 0.42, "id.policy_number": 0.99}


def test_missing_required_field_and_failed_agent_are_flagged():
    review = _review({"id": None, "discharge_summary": dict(DISCHARGE, diagnosis=None), "itemized_bill": None},
                     failed=["itemized_bill"])
    flagged = {r["field"]: r["reasons"] for r in review["needs_review"]}
    assert flagged["discharge_summary.diagnosis"] == ["missing"]
    assert flagged["itemized_bill"] == ["extraction_failed"]
    assert "id.policy_number" not in flagged  # optional, and the id agent did not run


@pytest.mark.parametrize("value,source,expected", [
    (3600.0, "Total Rs. 3,600.00", True),
    (3600.0, "Total Rs. 3,500.00", False),
    ("Jane  Testcase", "name: JANE TESTCASE", True),
    ("Dr. Ada Example.", "Dr. Ada Example", True),
    ("Pata name", "Patient name", False),
])
def test_in_source(value, source, expected):
    assert in_source(value, source) is expected


@pytest.mark.parametrize("text,iso", [("25-04-2026", "2026-04-25"), ("03 Jan 1986", "1986-01-03"),
                                      ("2026-05-04", "2026-05-04"), ("soon", None), (None, None)])
def test_parse_date_day_first(text, iso):
    d = parse_date(text)
    assert (d.isoformat() if d else None) == iso
