# Eval: stress split, gpt-4o-mini

Run 2026-12-16T18:24:31Z on commit `c656712`, 27 documents, label version 2.

| Metric | Value | Count |
| --- | --- | --- |
| Routing accuracy (pages) | 100.0% | 32/32 |
| Documents with every page routed right | 100.0% | 27/27 |
| id agent field F1 | 100.0% | tp 31, fp 0, fn 0 |
| discharge agent field F1 | 100.0% | tp 53, fp 0, fn 0 |
| bill agent field F1 | 100.0% | tp 87, fp 0, fn 0 |
| Diagnosis fuzzy match (ratio >= 0.85) | 100.0% | 11/11 |
| Documents fully correct (all fields) | 100.0% | 27/27 |
| Schema validity, first try | 100.0% | 41/41 |
| Schema validity after retries | 100.0% | 41/41, 0 retries |
| Job success | 100.0% | 27/27 |
| Latency p50 / p95 per document | 2.42 s / 6.46 s | |
| Tokens per document (prompt / completion) | 934.33 / 180.11 | |
| Cost per document | n/a | |

## Routing recall per type

| Type | Recall | Precision | Support |
| --- | --- | --- | --- |
| claim_forms | n/a | n/a | 0 |
| cheque_or_bank_details | n/a | n/a | 0 |
| identity_document | 100.0% | 100.0% | 5 |
| itemized_bill | 100.0% | 100.0% | 13 |
| discharge_summary | 100.0% | 100.0% | 14 |
| prescription | n/a | n/a | 0 |
| investigation_report | n/a | n/a | 0 |
| cash_receipt | n/a | n/a | 0 |
| other | n/a | n/a | 0 |

## Confusion matrix (rows: true type, columns: predicted)

| true \ pred | claim_form | cheque_or_ | identity_d | itemized_b | discharge_ | prescripti | investigat | cash_recei | other | multiple | unclassifi |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| claim_forms | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| cheque_or_bank_details | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| identity_document | 0 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| itemized_bill | 0 | 0 | 0 | 13 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| discharge_summary | 0 | 0 | 0 | 0 | 14 | 0 | 0 | 0 | 0 | 0 | 0 |
| prescription | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| investigation_report | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| cash_receipt | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| other | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

## Review flags (scalar fields of agents that ran)

| Metric | Value | Count |
| --- | --- | --- |
| Wrong fields caught by needs_review | n/a | 0/0 |
| Fields flagged for review | 18.9% | 21/111 |
| Flagged fields that were wrong | 0.0% | 0/21 |
| Wrong rate, confidence >= 0.9 | 0.0% | 0/94 |

Flag reasons: {'check_failed': 15, 'missing': 6}

Checks: {'bill_items_sum_to_total:fail': 4, 'bill_items_sum_to_total:pass': 6, 'bill_items_sum_to_total:skipped': 17, 'bill_line_qty_times_rate:fail': 4, 'bill_line_qty_times_rate:pass': 9, 'birth_before_admission:fail': 3, 'birth_before_admission:pass': 5, 'birth_before_admission:skipped': 19, 'discharge_not_before_admission:fail': 4, 'discharge_not_before_admission:pass': 10, 'discharge_not_before_admission:skipped': 13}

## Stress set: planted problems

Documents where every expected flag and failed check appeared: 27/27. Expected flags raised: 100.0%; expected check failures: 100.0%. Extra flags: 0; unexpected check failures: 0.

| Case | Detected | Docs with extra flags |
| --- | --- | --- |
| total_mismatch | 4/4 | 0 |
| line_arithmetic | 4/4 | 0 |
| dates_reversed | 4/4 | 0 |
| birth_after_admission | 3/3 | 0 |
| missing_total | 3/3 | 0 |
| missing_diagnosis | 3/3 | 0 |
| control | 6/6 | 0 |

Note: No verified price for this model in evals/pricing.json, so cost is not reported.
