# Eval: holdout split, gpt-4o-mini

Run 2026-12-16T17:50:31Z on commit `1f27815`, 15 documents, label version 2.

| Metric | Value | Count |
| --- | --- | --- |
| Routing accuracy (pages) | 100.0% | 28/28 |
| Documents with every page routed right | 100.0% | 15/15 |
| id agent field F1 | 100.0% | tp 15, fp 0, fn 0 |
| discharge agent field F1 | 100.0% | tp 12, fp 0, fn 0 |
| bill agent field F1 | 100.0% | tp 28, fp 0, fn 0 |
| Diagnosis fuzzy match (ratio >= 0.85) | 100.0% | 3/3 |
| Documents fully correct (all fields) | 100.0% | 15/15 |
| Schema validity, first try | 100.0% | 13/13 |
| Schema validity after retries | 100.0% | 13/13, 0 retries |
| Job success | 100.0% | 15/15 |
| Latency p50 / p95 per document | 2.49 s / 8.49 s | |
| Tokens per document (prompt / completion) | 763.40 / 110.67 | |
| Cost per document | n/a | |

## Routing recall per type

| Type | Recall | Precision | Support |
| --- | --- | --- | --- |
| claim_forms | 100.0% | 100.0% | 3 |
| cheque_or_bank_details | 100.0% | 100.0% | 2 |
| identity_document | 100.0% | 100.0% | 3 |
| itemized_bill | 100.0% | 100.0% | 5 |
| discharge_summary | 100.0% | 100.0% | 4 |
| prescription | 100.0% | 100.0% | 2 |
| investigation_report | 100.0% | 100.0% | 5 |
| cash_receipt | 100.0% | 100.0% | 2 |
| other | 100.0% | 100.0% | 2 |

## Confusion matrix (rows: true type, columns: predicted)

| true \ pred | claim_form | cheque_or_ | identity_d | itemized_b | discharge_ | prescripti | investigat | cash_recei | other | multiple | unclassifi |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| claim_forms | 3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| cheque_or_bank_details | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| identity_document | 0 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| itemized_bill | 0 | 0 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| discharge_summary | 0 | 0 | 0 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 0 |
| prescription | 0 | 0 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | 0 |
| investigation_report | 0 | 0 | 0 | 0 | 0 | 0 | 5 | 0 | 0 | 0 | 0 |
| cash_receipt | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | 0 | 0 |
| other | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | 0 |

## Review flags (scalar fields of agents that ran)

| Metric | Value | Count |
| --- | --- | --- |
| Wrong fields caught by needs_review | n/a | 0/0 |
| Fields flagged for review | 0.0% | 0/36 |
| Flagged fields that were wrong | n/a | 0/0 |
| Wrong rate, confidence >= 0.9 | 0.0% | 0/30 |

Flag reasons: none

Checks: {'bill_items_sum_to_total:pass': 3, 'bill_items_sum_to_total:skipped': 12, 'bill_line_qty_times_rate:pass': 3, 'birth_before_admission:pass': 4, 'birth_before_admission:skipped': 11, 'discharge_not_before_admission:pass': 3, 'discharge_not_before_admission:skipped': 12}

Note: No verified price for this model in evals/pricing.json, so cost is not reported.
