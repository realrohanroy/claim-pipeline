# Eval: golden split, gpt-4o-mini

Run 2026-12-16T15:08:21Z on commit `80b27fd`, 67 documents, label version 2.

| Metric | Value | Count |
| --- | --- | --- |
| Routing accuracy (pages) | 93.6% | 102/109 |
| Documents with every page routed right | 89.6% | 60/67 |
| id agent field F1 | 88.1% | tp 52, fp 1, fn 13 |
| discharge agent field F1 | 96.5% | tp 41, fp 0, fn 3 |
| bill agent field F1 | 100.0% | tp 89, fp 0, fn 0 |
| Diagnosis fuzzy match (ratio >= 0.85) | 90.9% | 10/11 |
| Documents fully correct (all fields) | 91.0% | 61/67 |
| Schema validity, first try | 100.0% | 42/42 |
| Job success | 100.0% | 67/67 |
| Latency p50 / p95 per document | 2.14 s / 8.32 s | |
| Tokens per document (prompt / completion) | 620.90 / 139.37 | |
| Cost per document | n/a | |

## Routing recall per type

| Type | Recall | Precision | Support |
| --- | --- | --- | --- |
| claim_forms | 81.8% | 100.0% | 11 |
| cheque_or_bank_details | 81.8% | 100.0% | 11 |
| identity_document | 72.7% | 100.0% | 11 |
| itemized_bill | 100.0% | 100.0% | 13 |
| discharge_summary | 100.0% | 100.0% | 14 |
| prescription | 100.0% | 100.0% | 11 |
| investigation_report | 100.0% | 100.0% | 14 |
| cash_receipt | 100.0% | 100.0% | 11 |
| other | 100.0% | 65.0% | 13 |

## Confusion matrix (rows: true type, columns: predicted)

| true \ pred | claim_form | cheque_or_ | identity_d | itemized_b | discharge_ | prescripti | investigat | cash_recei | other | multiple | unclassifi |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| claim_forms | 9 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | 0 |
| cheque_or_bank_details | 0 | 9 | 0 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | 0 |
| identity_document | 0 | 0 | 8 | 0 | 0 | 0 | 0 | 0 | 3 | 0 | 0 |
| itemized_bill | 0 | 0 | 0 | 13 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| discharge_summary | 0 | 0 | 0 | 0 | 14 | 0 | 0 | 0 | 0 | 0 | 0 |
| prescription | 0 | 0 | 0 | 0 | 0 | 11 | 0 | 0 | 0 | 0 | 0 |
| investigation_report | 0 | 0 | 0 | 0 | 0 | 0 | 14 | 0 | 0 | 0 | 0 |
| cash_receipt | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 11 | 0 | 0 | 0 |
| other | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 13 | 0 | 0 |

Note: No verified price for this model in evals/pricing.json, so cost is not reported.

## Gate: FAIL against baseline.json
- id_f1 dropped from 0.970 to 0.881 (tolerance 2 points)
