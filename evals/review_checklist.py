"""Write evals/LABEL_REVIEW.md from the label files.

    python -m evals.review_checklist
"""

import json
from pathlib import Path

from evals.generate import LABEL_VERSION, ROOT

RULES = """## 1. Labelling rules to confirm first

These rules decide hundreds of labels at once. If you disagree with one, change the rule in `evals/generate.py`, regenerate, and bump `LABEL_VERSION`.

- [ ] **An agent is only expected to return what is printed on the pages it reads.** The id agent reads claim forms, identity documents and discharge summaries (as `graph/workflow.py` does today). A bill that prints the patient name does not create an expected `patient_name`.
- [ ] **A field that is not printed is expected to be `null`.** Returning a value there counts as a false positive.
- [ ] **Scanned pages are scored on what is printed, not on what OCR can read.** If OCR fails, the pipeline loses those fields.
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
- [ ] **Stress documents expect what is printed, even when it is wrong.** A bill whose printed total does not match its lines expects that printed total, and `review_expected` lists the fields `needs_review` should flag and the checks that should fail. Controls expect no flags.
- [ ] **Data is fictional:** policy numbers start `TST-`, bank codes `TEST0`, surnames, hospitals and banks are invented. Gender is assigned at random and is not scored.
"""


def _fmt(v):
    return "null" if v is None else str(v)


def _doc_lines(label: dict) -> list[str]:
    runs = []
    for p in label["pages"]:
        t = p["type"] + (f" (scan: {p['scanned']})" if p["scanned"] != "no" else "")
        if runs and runs[-1][0] == t:
            runs[-1][1] += 1
        else:
            runs.append([t, 1])
    pages = ", ".join(f"{t} x{n}" if n > 1 else t for t, n in runs)
    tags = ", ".join(x for x in label["tags"] if x not in ("hard", "normal"))
    lines = [f"- [ ] **{label['id']}**{' (smoke)' if label['smoke'] else ''} {('`' + tags + '`') if tags else ''}: {pages}"]
    e = label["expected"]
    if e["id"]:
        lines.append(f"  - id: name `{_fmt(e['id']['patient_name'])}`, dob `{_fmt(e['id']['date_of_birth'])}`, "
                     f"policy `{_fmt(e['id']['policy_number'])}`")
    if e["discharge"]:
        d = e["discharge"]
        lines.append(f"  - discharge: `{_fmt(d['diagnosis'])}`, {_fmt(d['admission_date'])} to "
                     f"{_fmt(d['discharge_date'])}, `{_fmt(d['physician_name'])}`")
    if e["bill"]:
        lines.append(f"  - bill: {len(e['bill']['items'])} items, total `{_fmt(e['bill']['total_amount'])}`")
    if "review_expected" in label:
        r = label["review_expected"]
        lines.append(f"  - planted: {label['description']}; flag `{', '.join(r['flags']) or 'nothing'}`, "
                     f"checks fail `{', '.join(r['checks_fail']) or 'none'}`")
    return lines


def build() -> str:
    out = [f"# Label review checklist (label version {LABEL_VERSION})", "",
           "Nothing measured on this set should be trusted until these are checked. "
           "Open each `document.pdf` next to its `label.json`.", "", RULES,
           "## 2. Per-document checks", "",
           "For each row: the page types are right, and the expected values match what you can read in the PDF.", ""]
    for split in ("golden", "holdout", "stress"):
        out += [f"### {split}", ""]
        for f in sorted((ROOT / split).glob("*/label.json")):
            out += _doc_lines(json.loads(f.read_text(encoding="utf-8")))
        out.append("")
    return "\n".join(out) + "\n"


def main():
    path = ROOT / "LABEL_REVIEW.md"
    path.write_text(build(), encoding="utf-8")
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
