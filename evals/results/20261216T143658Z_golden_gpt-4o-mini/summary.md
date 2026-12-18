# Eval: golden split, gpt-4o-mini

Run 2026-12-16T14:36:58Z on commit `66d2641`, 67 documents, label version 2.

| Metric | Value | Count |
| --- | --- | --- |
| Routing accuracy (pages) | 89.9% | 98/109 |
| Documents with every page routed right | 91.0% | 61/67 |
| id agent field F1 | 87.0% | tp 57, fp 9, fn 8 |
| discharge agent field F1 | 82.9% | tp 34, fp 4, fn 10 |
| bill agent field F1 | 75.7% | tp 64, fp 16, fn 25 |
| Diagnosis fuzzy match (ratio >= 0.85) | 81.8% | 9/11 |
| Documents fully correct (all fields) | 82.1% | 55/67 |
| Schema validity, first try | 100.0% | 48/48 |
| Job success | 100.0% | 67/67 |
| Latency p50 / p95 per document | 2.58 s / 6.53 s | |
| Tokens per document (prompt / completion) | 498.81 / 132.85 | |
| Cost per document | n/a | |

## Routing recall per type

| Type | Recall | Precision | Support |
| --- | --- | --- | --- |
| claim_forms | 100.0% | 84.6% | 11 |
| cheque_or_bank_details | 100.0% | 100.0% | 11 |
| identity_document | 81.8% | 100.0% | 11 |
| itemized_bill | 76.9% | 83.3% | 13 |
| discharge_summary | 85.7% | 100.0% | 14 |
| prescription | 100.0% | 100.0% | 11 |
| investigation_report | 100.0% | 100.0% | 14 |
| cash_receipt | 90.9% | 100.0% | 11 |
| other | 76.9% | 58.8% | 13 |

## Confusion matrix (rows: true type, columns: predicted)

| true \ pred | claim_form | cheque_or_ | identity_d | itemized_b | discharge_ | prescripti | investigat | cash_recei | other | multiple | unclassifi |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| claim_forms | 11 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| cheque_or_bank_details | 0 | 11 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| identity_document | 0 | 0 | 9 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | 0 |
| itemized_bill | 0 | 0 | 0 | 10 | 0 | 0 | 0 | 0 | 3 | 0 | 0 |
| discharge_summary | 0 | 0 | 0 | 0 | 12 | 0 | 0 | 0 | 2 | 0 | 0 |
| prescription | 0 | 0 | 0 | 0 | 0 | 11 | 0 | 0 | 0 | 0 | 0 |
| investigation_report | 0 | 0 | 0 | 0 | 0 | 0 | 14 | 0 | 0 | 0 | 0 |
| cash_receipt | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 10 | 0 | 0 | 0 |
| other | 2 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |

Note: No verified price for this model in evals/pricing.json, so cost is not reported.

## Gate: FAIL against baseline.json
- routing_page_accuracy dropped from 0.964 to 0.899 (tolerance 2 points)
- discharge_f1 dropped from 0.884 to 0.829 (tolerance 2 points)
- bill_f1 dropped from 0.863 to 0.757 (tolerance 2 points)
