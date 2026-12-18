# Eval: holdout split, gpt-4o-mini

Run 2026-12-16T15:06:41Z on commit `00e7232`, 15 documents, label version 2.

| Metric | Value | Count |
| --- | --- | --- |
| Routing accuracy (pages) | 96.4% | 27/28 |
| Documents with every page routed right | 93.3% | 14/15 |
| id agent field F1 | 93.8% | tp 15, fp 2, fn 0 |
| discharge agent field F1 | 100.0% | tp 12, fp 0, fn 0 |
| bill agent field F1 | 100.0% | tp 28, fp 0, fn 0 |
| Diagnosis fuzzy match (ratio >= 0.85) | 100.0% | 3/3 |
| Documents fully correct (all fields) | 86.7% | 13/15 |
| Schema validity, first try | 100.0% | 14/14 |
| Job success | 100.0% | 15/15 |
| Latency p50 / p95 per document | 3.27 s / 9.21 s | |
| Tokens per document (prompt / completion) | 627.27 / 169.93 | |
| Cost per document | n/a | |

## Routing recall per type

| Type | Recall | Precision | Support |
| --- | --- | --- | --- |
| claim_forms | 100.0% | 75.0% | 3 |
| cheque_or_bank_details | 100.0% | 100.0% | 2 |
| identity_document | 100.0% | 100.0% | 3 |
| itemized_bill | 100.0% | 100.0% | 5 |
| discharge_summary | 100.0% | 100.0% | 4 |
| prescription | 100.0% | 100.0% | 2 |
| investigation_report | 100.0% | 100.0% | 5 |
| cash_receipt | 100.0% | 100.0% | 2 |
| other | 50.0% | 100.0% | 2 |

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
| other | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 |

Note: No verified price for this model in evals/pricing.json, so cost is not reported.
