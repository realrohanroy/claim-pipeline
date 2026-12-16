# Eval: golden split, gpt-4o-mini

Run 2026-12-16T17:44:58Z on commit `1f27815`, 67 documents, label version 2.

| Metric | Value | Count |
| --- | --- | --- |
| Routing accuracy (pages) | 100.0% | 109/109 |
| Documents with every page routed right | 100.0% | 67/67 |
| id agent field F1 | 99.2% | tp 64, fp 0, fn 1 |
| discharge agent field F1 | 96.5% | tp 41, fp 0, fn 3 |
| bill agent field F1 | 100.0% | tp 89, fp 0, fn 0 |
| Diagnosis fuzzy match (ratio >= 0.85) | 90.9% | 10/11 |
| Documents fully correct (all fields) | 98.5% | 66/67 |
| Schema validity, first try | 100.0% | 47/47 |
| Schema validity after retries | 100.0% | 47/47, 0 retries |
| Job success | 100.0% | 67/67 |
| Latency p50 / p95 per document | 1.37 s / 7.40 s | |
| Tokens per document (prompt / completion) | 660.42 / 84.07 | |
| Cost per document | n/a | |

## Routing recall per type

| Type | Recall | Precision | Support |
| --- | --- | --- | --- |
| claim_forms | 100.0% | 100.0% | 11 |
| cheque_or_bank_details | 100.0% | 100.0% | 11 |
| identity_document | 100.0% | 100.0% | 11 |
| itemized_bill | 100.0% | 100.0% | 13 |
| discharge_summary | 100.0% | 100.0% | 14 |
| prescription | 100.0% | 100.0% | 11 |
| investigation_report | 100.0% | 100.0% | 14 |
| cash_receipt | 100.0% | 100.0% | 11 |
| other | 100.0% | 100.0% | 13 |

## Confusion matrix (rows: true type, columns: predicted)

| true \ pred | claim_form | cheque_or_ | identity_d | itemized_b | discharge_ | prescripti | investigat | cash_recei | other | multiple | unclassifi |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| claim_forms | 11 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| cheque_or_bank_details | 0 | 11 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| identity_document | 0 | 0 | 11 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| itemized_bill | 0 | 0 | 0 | 13 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| discharge_summary | 0 | 0 | 0 | 0 | 14 | 0 | 0 | 0 | 0 | 0 | 0 |
| prescription | 0 | 0 | 0 | 0 | 0 | 11 | 0 | 0 | 0 | 0 | 0 |
| investigation_report | 0 | 0 | 0 | 0 | 0 | 0 | 14 | 0 | 0 | 0 | 0 |
| cash_receipt | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 11 | 0 | 0 | 0 |
| other | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 13 | 0 | 0 |

## Review flags (scalar fields of agents that ran)

| Metric | Value | Count |
| --- | --- | --- |
| Wrong fields caught by needs_review | 100.0% | 4/4 |
| Fields flagged for review | 3.1% | 4/130 |
| Flagged fields that were wrong | 100.0% | 4/4 |
| Wrong rate, confidence >= 0.9 | 0.0% | 0/116 |

Flag reasons: {'missing': 4}

Checks: {'bill_items_sum_to_total:pass': 11, 'bill_items_sum_to_total:skipped': 56, 'bill_line_qty_times_rate:pass': 11, 'birth_before_admission:pass': 22, 'birth_before_admission:skipped': 45, 'discharge_not_before_admission:pass': 10, 'discharge_not_before_admission:skipped': 57}

Note: No verified price for this model in evals/pricing.json, so cost is not reported.

## Gate: PASS against baseline.json
