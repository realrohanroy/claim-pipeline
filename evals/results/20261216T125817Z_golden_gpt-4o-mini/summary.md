# Eval: golden split, gpt-4o-mini

Run 2026-12-16T12:58:17Z on commit `648c6aa`, 67 documents, label version 1.

| Metric | Value | Count |
| --- | --- | --- |
| Routing accuracy (pages) | 96.4% | 106/110 |
| Documents with every page routed right | 94.0% | 63/67 |
| id agent field F1 | 87.9% | tp 58, fp 9, fn 7 |
| discharge agent field F1 | 88.4% | tp 38, fp 4, fn 6 |
| bill agent field F1 | 86.3% | tp 79, fp 15, fn 10 |
| Diagnosis fuzzy match (ratio >= 0.85) | 90.9% | 10/11 |
| Documents fully correct (all fields) | 85.1% | 57/67 |
| Schema validity, first try | 100.0% | 50/50 |
| Job success | 100.0% | 67/67 |
| Latency p50 / p95 per document | 2.57 s / 6.39 s | |
| Tokens per document (prompt / completion) | 522.21 / 141.66 | |
| Cost per document | n/a | |

## Routing recall per type

| Type | Recall | Precision | Support |
| --- | --- | --- | --- |
| claim_forms | 100.0% | 84.6% | 11 |
| cheque_or_bank_details | 100.0% | 100.0% | 11 |
| identity_document | 90.9% | 100.0% | 11 |
| itemized_bill | 100.0% | 93.3% | 14 |
| discharge_summary | 100.0% | 100.0% | 15 |
| prescription | 100.0% | 100.0% | 11 |
| investigation_report | 100.0% | 100.0% | 12 |
| cash_receipt | 100.0% | 100.0% | 11 |
| other | 78.6% | 91.7% | 14 |

## Confusion matrix (rows: true type, columns: predicted)

| true \ pred | claim_form | cheque_or_ | identity_d | itemized_b | discharge_ | prescripti | investigat | cash_recei | other | multiple | unclassifi |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| claim_forms | 11 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| cheque_or_bank_details | 0 | 11 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| identity_document | 0 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 |
| itemized_bill | 0 | 0 | 0 | 14 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| discharge_summary | 0 | 0 | 0 | 0 | 15 | 0 | 0 | 0 | 0 | 0 | 0 |
| prescription | 0 | 0 | 0 | 0 | 0 | 11 | 0 | 0 | 0 | 0 | 0 |
| investigation_report | 0 | 0 | 0 | 0 | 0 | 0 | 12 | 0 | 0 | 0 | 0 |
| cash_receipt | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 11 | 0 | 0 | 0 |
| other | 2 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 11 | 0 | 0 |

Note: No verified price for this model in evals/pricing.json, so cost is not reported.
