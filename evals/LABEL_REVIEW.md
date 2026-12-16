# Label review checklist (label version 2)

Nothing measured on this set should be trusted until these are checked. Open each `document.pdf` next to its `label.json`.

## 1. Labelling rules to confirm first

These rules decide hundreds of labels at once. If you disagree with one, change the rule in `evals/generate.py`, regenerate, and bump `LABEL_VERSION`.

- [ ] **An agent is only expected to return what is printed on the pages it reads.** The id agent reads claim forms, identity documents and discharge summaries (as `graph/workflow.py` does today). A bill that prints the patient name does not create an expected `patient_name`.
- [ ] **A field that is not printed is expected to be `null`.** Returning a value there counts as a false positive.
- [ ] **Scanned pages are scored on what is printed, not on what OCR can read.** If OCR fails, the pipeline loses those fields. (The pipeline OCRs at 72 dpi; the same scan reads cleanly at 150 dpi, so expect low scores on scans until that is fixed.)
- [ ] **Numeric dates are day-first** (`18/03/2026` is 18 March).
- [ ] **Line items are matched on name and amount only.** Quantity and rate are not scored. Each correct item counts like one field in the bill agent's F1, so long bills weigh more.
- [ ] **Physician names keep the `Dr.` prefix in labels**, and normalisation strips honorifics before comparing.
- [ ] **Diagnosis is compared exactly after normalisation**; a fuzzy match (ratio >= 0.85) is reported separately. The LLM-as-judge score from the PRD is not built yet.
- [ ] **Look-alike documents carry their true type.** The rows marked `lookalike` below are deliberately confusable; check you agree with each type:
  - claim form with a bank-details section → `claim_forms`
  - cheque made out to the hospital with the bill amount → `cheque_or_bank_details`
  - insurance e-card that explains how to claim → `identity_document`
  - "Statement of Charges" showing amount paid and balance → `itemized_bill`
  - "Clinical Summary" with a long medication list → `discharge_summary`
  - prescription that states a diagnosis and review date → `prescription`
  - lab report with a "Summary of findings" → `investigation_report`
  - receipt that lists three charges → `cash_receipt` (the bill agent is not expected to extract it)
  - hospital tariff card listing prices → `other`
- [ ] **A covering letter to the insurer, a blank page, visiting hours and general terms are `other`.** (The first baseline routed two covering letters to `claim_forms`; decide whether that is a model error or a label to change.)
- [ ] **Claim bundles put filler pages after the claim form and the discharge summary and bill last**, so in bundles over 10 pages the pages the extraction agents need sit past page 10.
- [ ] **Data is fictional:** policy numbers start `TST-`, bank codes `TEST0`, surnames, hospitals and banks are invented. Gender is assigned at random and is not scored.

## 2. Per-document checks

For each row: the page types are right, and the expected values match what you can read in the PDF.

### golden

- [ ] **g001** (smoke) : claim_forms
  - id: name `Riya Brackenridge`, dob `1983-11-22`, policy `TST-767184-H`
- [ ] **g002** : claim_forms
  - id: name `Farhan Marrowind`, dob `1998-10-27`, policy `TST-145734-B`
- [ ] **g003** : claim_forms
  - id: name `Anika Brackenridge`, dob `1950-08-28`, policy `TST-847822-D`
- [ ] **g004** `scan_clean`: claim_forms (scan: clean)
  - id: name `Sana Larkmoor`, dob `1995-05-03`, policy `TST-934481-B`
- [ ] **g005** (smoke) `blurry`: claim_forms (scan: blurry)
  - id: name `Riya Brackenridge`, dob `1967-08-05`, policy `TST-353741-A`
- [ ] **g006** `mixed`: claim_forms
  - id: name `Neel Wrenfield`, dob `1997-08-24`, policy `TST-587833-F`
- [ ] **g007** `lookalike`: claim_forms
  - id: name `Imran Dellacourt`, dob `1962-05-24`, policy `TST-985783-F`
- [ ] **g008** (smoke) : cheque_or_bank_details
- [ ] **g009** : cheque_or_bank_details
- [ ] **g010** : cheque_or_bank_details
- [ ] **g011** `scan_clean`: cheque_or_bank_details (scan: clean)
- [ ] **g012** (smoke) `blurry`: cheque_or_bank_details (scan: blurry)
- [ ] **g013** `missing`: cheque_or_bank_details
- [ ] **g014** `lookalike`: cheque_or_bank_details
- [ ] **g015** (smoke) : identity_document
  - id: name `Kavya Sablecrest`, dob `1953-10-29`, policy `null`
- [ ] **g016** : identity_document
  - id: name `Nisha Dellacourt`, dob `1991-07-27`, policy `TST-964019-C`
- [ ] **g017** : identity_document
  - id: name `Asha Sablecrest`, dob `1981-02-14`, policy `TST-975298-E`
- [ ] **g018** `scan_clean`: identity_document (scan: clean)
  - id: name `Leela Brackenridge`, dob `2002-04-03`, policy `null`
- [ ] **g019** (smoke) `blurry`: identity_document (scan: blurry)
  - id: name `Kabir Larkmoor`, dob `1984-02-04`, policy `null`
- [ ] **g020** `mixed`: identity_document
  - id: name `Kabir Quillfeather`, dob `1979-02-07`, policy `TST-434246-D`
- [ ] **g021** `lookalike`: identity_document
  - id: name `Ira Corvane`, dob `1961-02-21`, policy `TST-606564-D`
- [ ] **g022** (smoke) : itemized_bill
  - bill: 8 items, total `16800.0`
- [ ] **g023** `multi_page`: itemized_bill x2
  - bill: 14 items, total `61250.0`
- [ ] **g024** : itemized_bill
  - bill: 8 items, total `46600.0`
- [ ] **g025** `scan_clean`: itemized_bill (scan: clean)
  - bill: 7 items, total `45500.0`
- [ ] **g026** `blurry`: itemized_bill (scan: blurry)
  - bill: 4 items, total `26700.0`
- [ ] **g027** `missing`: itemized_bill
  - bill: 7 items, total `60500.0`
- [ ] **g028** `lookalike`: itemized_bill
  - bill: 4 items, total `10050.0`
- [ ] **g029** (smoke) : discharge_summary
  - id: name `Omar Dellacourt`, dob `1950-01-09`, policy `null`
  - discharge: `Cellulitis of right leg`, 2026-06-17 to 2026-06-21, `Dr. Riya Rookwell`
- [ ] **g030** `multi_page`: discharge_summary x2
  - id: name `Ira Ashgrove`, dob `null`, policy `TST-274897-F`
  - discharge: `Fracture of left distal radius`, 2026-03-08 to 2026-03-09, `Dr. Imran Brackenridge`
- [ ] **g031** : discharge_summary
  - id: name `Kavya Hollowmere`, dob `null`, policy `TST-148103-F`
  - discharge: `Type 2 diabetes mellitus with hyperglycaemia`, 2026-08-11 to 2026-08-12, `Dr. Kabir Quillfeather`
- [ ] **g032** `scan_clean`: discharge_summary (scan: clean)
  - id: name `Imran Brackenridge`, dob `1985-01-05`, policy `null`
  - discharge: `Acute gastroenteritis with dehydration`, 2026-04-16 to 2026-04-24, `Dr. Kabir Hollowmere`
- [ ] **g033** `blurry`: discharge_summary (scan: blurry)
  - id: name `Ira Wrenfield`, dob `null`, policy `null`
  - discharge: `Acute gastroenteritis with dehydration`, 2026-05-04 to 2026-05-05, `Dr. Tara Wrenfield`
- [ ] **g034** `mixed`: discharge_summary
  - id: name `Kavya Vesperline`, dob `2003-07-25`, policy `TST-528936-B`
  - discharge: `Acute appendicitis`, 2026-08-21 to 2026-08-27, `Dr. Sana Oakhaven`
- [ ] **g035** `lookalike`: discharge_summary
  - id: name `Sana Thistlewood`, dob `1994-03-21`, policy `null`
  - discharge: `Acute bronchitis`, 2026-05-31 to 2026-06-08, `Dr. Tara Oakhaven`
- [ ] **g036** (smoke) : prescription
- [ ] **g037** : prescription
- [ ] **g038** : prescription
- [ ] **g039** `scan_clean`: prescription (scan: clean)
- [ ] **g040** `blurry`: prescription (scan: blurry)
- [ ] **g041** `mixed`: prescription
- [ ] **g042** `lookalike`: prescription
- [ ] **g043** (smoke) : investigation_report
- [ ] **g044** `multi_page`: investigation_report x2
- [ ] **g045** : investigation_report
- [ ] **g046** `scan_clean`: investigation_report (scan: clean)
- [ ] **g047** `blurry`: investigation_report (scan: blurry)
- [ ] **g048** `missing`: investigation_report
- [ ] **g049** `lookalike`: investigation_report
- [ ] **g050** (smoke) : cash_receipt
- [ ] **g051** : cash_receipt
- [ ] **g052** : cash_receipt
- [ ] **g053** `scan_clean`: cash_receipt (scan: clean)
- [ ] **g054** `blurry`: cash_receipt (scan: blurry)
- [ ] **g055** `mixed`: cash_receipt
- [ ] **g056** (smoke) `lookalike`: cash_receipt
- [ ] **g057** (smoke) : other
- [ ] **g058** : other
- [ ] **g059** : other
- [ ] **g060** `scan_clean`: other (scan: clean)
- [ ] **g061** `blurry`: other (scan: blurry)
- [ ] **g062** `blank`: other
- [ ] **g063** `lookalike`: other
- [ ] **g064** (smoke) `bundle`: claim_forms, other, identity_document, prescription, investigation_report, cheque_or_bank_details, cash_receipt, discharge_summary, itemized_bill
  - id: name `Leela Oakhaven`, dob `1989-10-24`, policy `TST-601088-H`
  - discharge: `Dengue fever`, 2026-10-15 to 2026-10-19, `Dr. Dev Brackenridge`
  - bill: 7 items, total `15000.0`
- [ ] **g065** `bundle, scanned_pages`: claim_forms, other, identity_document (scan: clean), prescription, investigation_report, cheque_or_bank_details, cash_receipt, discharge_summary, itemized_bill
  - id: name `Farhan Hollowmere`, dob `1986-01-03`, policy `TST-981543-F`
  - discharge: `Dengue fever`, 2026-03-26 to 2026-03-29, `Dr. Imran Fenwhistle`
  - bill: 6 items, total `23800.0`
- [ ] **g066** `bundle, over_10_pages`: claim_forms, other, identity_document, prescription, investigation_report x2, cheque_or_bank_details, cash_receipt, discharge_summary x2, itemized_bill
  - id: name `Ira Ashgrove`, dob `1950-01-08`, policy `TST-177639-C`
  - discharge: `Acute appendicitis`, 2026-04-11 to 2026-04-16, `Dr. Arjun Penhallow`
  - bill: 7 items, total `19200.0`
- [ ] **g067** (smoke) `bundle, scanned_pages, over_10_pages`: claim_forms (scan: clean), other x3, identity_document, prescription, investigation_report x2, cheque_or_bank_details, cash_receipt (scan: clean), discharge_summary x2, itemized_bill x2
  - id: name `Kavya Dellacourt`, dob `1952-04-19`, policy `TST-201801-A`
  - discharge: `Cellulitis of right leg`, 2026-09-17 to 2026-09-22, `Dr. Vikram Hollowmere`
  - bill: 6 items, total `24100.0`

### holdout

- [ ] **h001** : claim_forms
  - id: name `Neel Penhallow`, dob `1966-01-26`, policy `TST-466794-E`
- [ ] **h002** `blurry`: cheque_or_bank_details (scan: blurry)
- [ ] **h003** `lookalike`: identity_document
  - id: name `Leela Corvane`, dob `1990-11-06`, policy `TST-209615-C`
- [ ] **h004** : itemized_bill
  - bill: 5 items, total `15050.0`
- [ ] **h005** `scan_clean`: discharge_summary (scan: clean)
  - id: name `Farhan Vesperline`, dob `null`, policy `null`
  - discharge: `Cellulitis of right leg`, 2026-04-25 to 2026-05-03, `Dr. Omar Vesperline`
- [ ] **h006** : prescription
- [ ] **h007** `lookalike`: investigation_report
- [ ] **h008** : cash_receipt
- [ ] **h009** `blurry`: other (scan: blurry)
- [ ] **h010** `multi_page`: itemized_bill x2
  - bill: 14 items, total `92900.0`
- [ ] **h011** `mixed`: discharge_summary
  - id: name `Sana Quillfeather`, dob `1960-05-07`, policy `null`
  - discharge: `Acute bronchitis`, 2026-04-25 to 2026-04-28, `Dr. Farhan Vesperline`
- [ ] **h012** `missing`: claim_forms
  - id: name `Riya Ashgrove`, dob `null`, policy `TST-391322-C`
- [ ] **h013** `multi_page`: investigation_report x2
- [ ] **h014** `missing`: identity_document
  - id: name `Anika Dellacourt`, dob `null`, policy `null`
- [ ] **h015** `bundle, over_10_pages, scanned_pages`: claim_forms, other, identity_document, prescription, investigation_report x2, cheque_or_bank_details, cash_receipt, discharge_summary (scan: clean) x2, itemized_bill x2
  - id: name `Kavya Ashgrove`, dob `1980-10-04`, policy `TST-112074-C`
  - discharge: `Acute gastroenteritis with dehydration`, 2026-09-20 to 2026-09-21, `Dr. Asha Marrowind`
  - bill: 6 items, total `16750.0`

