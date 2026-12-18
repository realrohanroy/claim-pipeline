import pytest

from evals.score import (
    MULTIPLE, UNCLASSIFIED, pages_from_classification, prf, routing_metrics, runtime_metrics,
    schema_metrics, field_metrics, review_metrics,
)


def _label(doc_id, types, expected=None):
    exp = {"id": None, "discharge": None, "bill": None} | (expected or {})
    return {"id": doc_id, "pages": [{"page": i, "type": t} for i, t in enumerate(types)], "expected": exp}


def test_prf():
    assert prf(3, 1, 1) == {"precision": 0.75, "recall": 0.75, "f1": 0.75, "tp": 3, "fp": 1, "fn": 1}
    assert prf(0, 0, 0)["f1"] is None
    assert prf(0, 2, 0)["f1"] == 0.0


def test_pages_from_classification():
    cls = {"itemized_bill": [0, "1"], "other": [1], "claim_forms": ["x"]}
    assert pages_from_classification(cls, 3) == ["itemized_bill", MULTIPLE, UNCLASSIFIED]


def test_routing_metrics_counts_confusions():
    labels = [_label("a", ["itemized_bill", "cash_receipt"]), _label("b", ["other"])]
    results = [{"pred_pages": ["itemized_bill", "itemized_bill"]}, {"pred_pages": ["other"]}]
    r = routing_metrics(labels, results)
    assert r["page_accuracy"] == pytest.approx(2 / 3)
    assert r["documents_fully_correct"] == 1
    assert r["confusion"]["cash_receipt"]["itemized_bill"] == 1
    assert r["per_class"]["itemized_bill"]["precision"] == 0.5
    assert r["per_class"]["cash_receipt"]["recall"] == 0.0


def test_field_metrics_scalar_and_items():
    label = _label("a", ["discharge_summary", "itemized_bill"], {
        "id": {"patient_name": "Asha Oakhaven", "date_of_birth": "1990-01-02", "policy_number": None},
        "discharge": {"diagnosis": "Dengue fever", "admission_date": "2026-01-01",
                      "discharge_date": "2026-01-03", "physician_name": "Dr. Neel Rookwell"},
        "bill": {"items": [{"name": "ECG", "amount": 300.0}, {"name": "Pharmacy", "amount": 1200.0}],
                 "total_amount": 1500.0},
    })
    result = {"outputs": {
        "id": {"patient_name": "ASHA OAKHAVEN", "date_of_birth": "02/01/1990", "policy_number": "TST-1"},  # last is FP
        "discharge": {"diagnosis": "dengue fever.", "admission_date": "01 Jan 2026",
                      "discharge_date": "2026-01-04", "physician_name": "Neel Rookwell"},  # one wrong date
        "bill": {"items": [{"name": "ECG", "amount": "300"}, {"name": "Pharmacy", "amount": 1100},
                           "garbage"], "total_amount": "1,500.00"},
    }}
    f = field_metrics([label], [result])
    assert (f["agents"]["id"]["tp"], f["agents"]["id"]["fp"], f["agents"]["id"]["fn"]) == (2, 1, 0)
    assert (f["agents"]["discharge"]["tp"], f["agents"]["discharge"]["fp"], f["agents"]["discharge"]["fn"]) == (3, 1, 1)
    items = f["agents"]["bill"]["per_field"]["line_items"]
    assert (items["tp"], items["fp"], items["fn"]) == (1, 1, 1)
    assert f["agents"]["bill"]["per_field"]["total_amount"]["tp"] == 1
    assert f["documents_exact_match"] == 0


def test_field_metrics_penalises_output_where_none_expected():
    f = field_metrics([_label("a", ["other"])], [{"outputs": {"bill": {"items": [], "total_amount": 50}}}])
    assert f["agents"]["bill"]["fp"] == 1
    assert f["documents_exact_match"] == 0


def test_field_metrics_perfect_doc_is_exact():
    f = field_metrics([_label("a", ["prescription"])], [{"outputs": {}}])
    assert f["documents_exact_match"] == 1


def test_schema_metrics_reasons():
    results = [
        {"agent_calls": {"id": "ok", "discharge": "error", "bill": "ok"},
         "outputs": {"id": {"patient_name": "A"}, "discharge": {}, "bill": {"items": [{"amount": 1}]}}},
        {"agent_calls": {"id": "ok", "discharge": None, "bill": None}, "outputs": {"id": {}}},
    ]
    s = schema_metrics(results)
    assert (s["valid"], s["total"]) == (1, 4)
    assert s["per_agent"]["discharge"] == {"runs": 1, "call_error": 1}
    assert s["per_agent"]["bill"] == {"runs": 1, "schema_error": 1}
    assert s["per_agent"]["id"] == {"runs": 2, "valid_first_try": 1, "valid_after_retries": 1, "bad_response": 1}


def test_schema_metrics_from_attempt_log():
    results = [
        {"agent_meta": {"id": {"attempts": ["valid"]}, "discharge": {"attempts": ["schema_error", "valid"]},
                        "bill": None}},
        {"agent_meta": {"id": {"attempts": ["bad_response"] * 3}, "discharge": None,
                        "bill": {"attempts": ["call_error"]}}},
    ]
    s = schema_metrics(results)
    assert (s["valid"], s["valid_after_retries"], s["total"]) == (1, 2, 4)
    assert s["retries"] == 1 + 2
    assert s["per_agent"]["id"]["bad_response"] == 3
    assert s["per_agent"]["bill"]["call_error"] == 1


def test_review_metrics_counts_caught_and_false_flags():
    label = {"id": "x", "expected": {
        "id": {"patient_name": "Jane Testcase", "date_of_birth": "1990-01-01", "policy_number": None},
        "discharge": None, "bill": {"items": [], "total_amount": 100.0}}}
    result = {
        "outputs": {"id": {"patient_name": "Jane Testcase", "date_of_birth": "1990-01-01", "policy_number": "IP9"},
                    "bill": {"items": [], "total_amount": 100.0}},
        "review": {
            "needs_review": [{"field": "id.policy_number", "reasons": ["not_in_source"]},
                             {"field": "itemized_bill.total_amount", "reasons": ["low_confidence"]}],
            "confidence": {"id.patient_name": 0.99, "id.policy_number": 0.5, "itemized_bill.total_amount": 0.6},
            "checks": [{"name": "bill_items_sum_to_total", "status": "skipped"}]},
    }
    rv = review_metrics([label], [result], threshold=0.9)
    assert (rv["fields_judged"], rv["wrong_fields"], rv["flagged_fields"], rv["wrong_and_flagged"]) == (4, 1, 2, 1)
    assert rv["catch_rate"] == 1.0 and rv["flag_precision"] == 0.5
    assert rv["flag_reasons"] == {"not_in_source": 1, "low_confidence": 1}
    assert rv["confidence_buckets"] == {"high": {"fields": 1, "wrong": 0}, "low": {"fields": 2, "wrong": 1}}
    assert rv["checks"] == {"bill_items_sum_to_total:skipped": 1}


def test_review_metrics_absent_without_review():
    assert review_metrics([], []) is None


def test_runtime_metrics():
    results = [{"status": "ok", "latency_s": float(i), "prompt_tokens": 10, "completion_tokens": 2, "cost_usd": None}
               for i in range(1, 21)] + [{"status": "failed", "latency_s": 99.0}]
    rt = runtime_metrics(results)
    assert rt["jobs_ok"] == 20 and rt["jobs_total"] == 21
    assert rt["latency_p50_s"] == pytest.approx(10.5)
    assert rt["latency_p95_s"] == pytest.approx(19.05)
    assert rt["cost_per_doc_usd"] is None and "pricing" in rt["cost_note"]
