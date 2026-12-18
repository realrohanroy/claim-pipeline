# Eval: golden split, gpt-4o-mini

Run 2026-12-16T15:11:56Z on commit `80b27fd`, 67 documents, label version 2.

| Metric | Value | Count |
| --- | --- | --- |
| Routing accuracy (pages) | 92.7% | 101/109 |
| Documents with every page routed right | 88.1% | 59/67 |
| id agent field F1 | 90.9% | tp 55, fp 1, fn 10 |
| discharge agent field F1 | 96.5% | tp 41, fp 0, fn 3 |
| bill agent field F1 | 100.0% | tp 89, fp 0, fn 0 |
| Diagnosis fuzzy match (ratio >= 0.85) | 90.9% | 10/11 |
| Documents fully correct (all fields) | 92.5% | 62/67 |
| Schema validity, first try | 100.0% | 43/43 |
| Job success | 100.0% | 67/67 |
| Latency p50 / p95 per document | 2.24 s / 8.32 s | |
| Tokens per document (prompt / completion) | 624.00 / 139.97 | |
| Cost per document | n/a | |

## Routing recall per type

| Type | Recall | Precision | Support |
| --- | --- | --- | --- |
| claim_forms | 90.9% | 100.0% | 11 |
| cheque_or_bank_details | 63.6% | 100.0% | 11 |
| identity_document | 72.7% | 100.0% | 11 |
| itemized_bill | 100.0% | 100.0% | 13 |
| discharge_summary | 100.0% | 100.0% | 14 |
| prescription | 100.0% | 100.0% | 11 |
| investigation_report | 100.0% | 100.0% | 14 |
| cash_receipt | 100.0% | 100.0% | 11 |
| other | 100.0% | 61.9% | 13 |

## Confusion matrix (rows: true type, columns: predicted)

| true \ pred | claim_form | cheque_or_ | identity_d | itemized_b | discharge_ | prescripti | investigat | cash_recei | other | multiple | unclassifi |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| claim_forms | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 |
| cheque_or_bank_details | 0 | 7 | 0 | 0 | 0 | 0 | 0 | 0 | 4 | 0 | 0 |
| identity_document | 0 | 0 | 8 | 0 | 0 | 0 | 0 | 0 | 3 | 0 | 0 |
| itemized_bill | 0 | 0 | 0 | 13 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| discharge_summary | 0 | 0 | 0 | 0 | 14 | 0 | 0 | 0 | 0 | 0 | 0 |
| prescription | 0 | 0 | 0 | 0 | 0 | 11 | 0 | 0 | 0 | 0 | 0 |
| investigation_report | 0 | 0 | 0 | 0 | 0 | 0 | 14 | 0 | 0 | 0 | 0 |
| cash_receipt | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 11 | 0 | 0 | 0 |
| other | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 13 | 0 | 0 |

Note: No verified price for this model in evals/pricing.json, so cost is not reported.

## Gate: FAIL against baseline.json
- routing_page_accuracy dropped from 0.954 to 0.927 (tolerance 2 points)
- id_f1 dropped from 0.970 to 0.909 (tolerance 2 points)
