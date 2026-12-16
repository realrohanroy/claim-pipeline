"""The stress split: planted problems must really be printed, and controls must be clean."""

import json
import re
from datetime import date

import pymupdf
import pytest

from evals import generate
from evals.score import stress_metrics
from services.review import build_review

STRESS = generate.ROOT / "stress"


@pytest.fixture(scope="module")
def docs():
    out = []
    for p in sorted(STRESS.glob("*/label.json")):
        label = json.loads(p.read_text(encoding="utf-8"))
        text = "\n".join(page.get_text() for page in pymupdf.open(p.parent / "document.pdf"))
        out.append((label, text))
    return out


def _case(label):
    return label["tags"][1] if label["tags"][1] != "control" else "control"


def _num(s):
    return float(s.replace(",", ""))


def test_committed_stress_set_matches_generator(tmp_path):
    generate.write_split(generate.plan_stress(generate.STRESS_SEED), "stress", generate.STRESS_SEED, tmp_path)
    for fresh in sorted((tmp_path / "stress").glob("*/label.json")):
        committed = STRESS / fresh.parent.name / "label.json"
        assert json.loads(fresh.read_text(encoding="utf-8")) == json.loads(committed.read_text(encoding="utf-8"))


def test_every_case_is_present(docs):
    cases = {}
    for label, _ in docs:
        cases[_case(label)] = cases.get(_case(label), 0) + 1
    assert cases == {"total_mismatch": 4, "line_arithmetic": 4, "dates_reversed": 4, "birth_after_admission": 3,
                     "missing_total": 3, "missing_diagnosis": 3, "control": 6}


def test_planted_problems_are_in_the_labels(docs):
    for label, text in docs:
        e, case = label["expected"], _case(label)
        bill, dis, ident = e["bill"], e["discharge"], e["id"]
        if case == "total_mismatch":
            assert abs(sum(i["amount"] for i in bill["items"]) - bill["total_amount"]) > 1.0, label["id"]
            assert f"{bill['total_amount']:,.2f}" in text
        elif case == "missing_total":
            assert bill["total_amount"] is None and "Total Amount" not in text
        elif case == "dates_reversed":
            assert dis["discharge_date"] < dis["admission_date"]
        elif case == "birth_after_admission":
            assert ident["date_of_birth"] > dis["admission_date"]
        elif case == "missing_diagnosis":
            assert dis["diagnosis"] is None and "Diagnosis" not in text


def test_line_arithmetic_fault_is_printed(docs):
    for label, text in docs:
        if _case(label) != "line_arithmetic":
            continue
        [flag] = label["review_expected"]["flags"]
        k = int(re.search(r"\[(\d+)\]", flag).group(1))
        item = label["expected"]["bill"]["items"][k]
        lines = text.splitlines()
        i = lines.index(item["name"])
        qty, rate, amount = int(lines[i + 1]), _num(lines[i + 2]), _num(lines[i + 3])
        assert amount == item["amount"] and qty * rate != amount


def test_controls_pass_every_check_from_their_labels(docs):
    """With a perfect extraction (the label itself), controls raise no flag and fail no check."""
    for label, text in docs:
        if _case(label) != "control":
            continue
        e = label["expected"]
        extracted = {"id": e["id"], "discharge_summary": e["discharge"], "itemized_bill": e["bill"]}
        review = build_review(extracted, {k: text for k in extracted}, {}, [], 0.9, today=date(2026, 12, 16))
        # Labels hold ISO dates while the PDF prints another format, so grounding of dates is not testable here.
        flags = [r for r in review["needs_review"] if r["reasons"] != ["not_in_source"] or "date" not in r["field"]]
        assert flags == [], label["id"]
        assert all(c["status"] in ("pass", "skipped") for c in review["checks"])
        assert label["review_expected"] == {"flags": [], "checks_fail": []}


def test_stress_metrics_scoring():
    labels = [
        {"id": "a", "tags": ["stress", "total_mismatch"],
         "review_expected": {"flags": ["itemized_bill.total_amount"], "checks_fail": ["bill_items_sum_to_total"]}},
        {"id": "b", "tags": ["stress", "control"], "review_expected": {"flags": [], "checks_fail": []}},
        {"id": "c", "tags": ["stress", "dates_reversed"],
         "review_expected": {"flags": ["discharge_summary.admission_date", "discharge_summary.discharge_date"],
                             "checks_fail": ["discharge_not_before_admission"]}},
    ]
    results = [
        {"review": {"needs_review": [{"field": "itemized_bill.total_amount", "reasons": ["check_failed:x"]}],
                    "checks": [{"name": "bill_items_sum_to_total", "status": "fail"}]}},
        {"review": {"needs_review": [{"field": "id.policy_number", "reasons": ["not_in_source"]}], "checks": []}},
        {"review": {"needs_review": [{"field": "discharge_summary.discharge_date", "reasons": ["check_failed:x"]}],
                    "checks": [{"name": "discharge_not_before_admission", "status": "fail"}]}},
    ]
    st = stress_metrics(labels, results)
    assert (st["documents"], st["detected"]) == (3, 1)
    assert st["flag_recall"] == 2 / 3 and st["check_recall"] == 1.0
    assert st["extra_flags"] == 1
    assert st["per_case"]["control"] == {"docs": 1, "detected": 0, "docs_with_extra_flags": 1}
    assert st["extra_examples"] == [{"id": "b", "extra_flags": {"id.policy_number": ["not_in_source"]},
                                     "unexpected_check_failures": []}]
