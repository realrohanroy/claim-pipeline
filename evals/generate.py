"""Generate the synthetic golden, holdout and stress sets.

    python -m evals.generate                    # writes evals/golden, evals/holdout, evals/stress
    python -m evals.generate --splits stress    # only the stress set

Everything here is fictional: invented surnames, made-up hospitals and banks,
policy numbers prefixed TST-, bank codes prefixed TEST. Output is seeded, so
re-running produces the same documents and labels.

Labels are grounded by construction: every page records the facts printed on
it, and the expected extraction for each agent is assembled only from facts
printed on the pages that agent reads (see app.schemas.AGENT_PAGE_TYPES). A
field that is not printed is expected to be null.
"""

import argparse
import io
import json
import random
import shutil
import textwrap
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

import pymupdf
from PIL import Image, ImageDraw, ImageFilter

from app.schemas import AGENT_PAGE_TYPES, DOC_TYPES

ROOT = Path(__file__).parent
LABEL_VERSION = 2
GOLDEN_SEED = 20261216
HOLDOUT_SEED = 77001
STRESS_SEED = 31337
W, H = 595, 842  # A4 in points

FIRST = ["Asha", "Rohan", "Meera", "Kabir", "Leela", "Tarun", "Nisha", "Arjun", "Ira", "Dev",
         "Sana", "Vikram", "Tara", "Imran", "Kavya", "Neel", "Riya", "Omar", "Anika", "Farhan"]
LAST = ["Quillfeather", "Marrowind", "Ashgrove", "Thistlewood", "Brackenridge", "Fenwhistle",
        "Corvane", "Dellacourt", "Oakhaven", "Penhallow", "Larkmoor", "Vesperline", "Rookwell",
        "Hollowmere", "Sablecrest", "Wrenfield"]
HOSPITALS = [
    ("Larkspur General Hospital", "14 Example Road, Testville 000001"),
    ("Eastmere Care Hospital", "2 Sample Lane, Mockford 000002"),
    ("Silverbirch Multispeciality Centre", "88 Placeholder Street, Fictiona 000003"),
    ("Harbourview Medical Centre", "5 Demo Avenue, Nowhere Bay 000004"),
]
BANKS = ["Testbank of Example", "Mockford Co-operative Bank", "Placeholder National Bank"]
DIAGNOSES = [
    "Acute appendicitis", "Community-acquired pneumonia", "Dengue fever",
    "Type 2 diabetes mellitus with hyperglycaemia", "Fracture of left distal radius",
    "Acute gastroenteritis with dehydration", "Right ureteric calculus", "Viral fever",
    "Cellulitis of right leg", "Acute bronchitis",
]
MEDICINES = ["Tab. Paracetamol 500 mg", "Tab. Pantoprazole 40 mg", "Cap. Amoxicillin 500 mg",
             "Tab. Cetirizine 10 mg", "Syp. Lactulose 15 ml", "Tab. Metformin 500 mg",
             "Inj. Ceftriaxone 1 g", "ORS sachets"]
BILL_CATALOG = [
    ("Room charges (general ward)", 1500, 3500), ("Nursing charges", 400, 900),
    ("Doctor consultation", 600, 1500), ("Pharmacy", 300, 4000), ("Laboratory tests", 400, 3000),
    ("X-ray chest PA view", 400, 900), ("Ultrasound abdomen", 900, 2200), ("Operation theatre charges", 5000, 15000),
    ("Surgical consumables", 800, 5000), ("Anaesthesia charges", 2000, 6000), ("IV fluids", 150, 600),
    ("ECG", 200, 500), ("Dietician consultation", 300, 700), ("Physiotherapy session", 400, 900),
    ("Blood transfusion charges", 1500, 3500), ("Ambulance charges", 800, 2500),
]
LAB_TESTS = [("Haemoglobin", "g/dL", (11.0, 16.5), "12.0 - 16.0"), ("Total leukocyte count", "/cumm", (4000, 15000), "4000 - 11000"),
             ("Platelet count", "lakh/cumm", (0.8, 3.8), "1.5 - 4.0"), ("Serum creatinine", "mg/dL", (0.6, 1.8), "0.6 - 1.2"),
             ("Fasting blood sugar", "mg/dL", (80, 260), "70 - 100"), ("Serum sodium", "mmol/L", (128, 146), "135 - 145"),
             ("C-reactive protein", "mg/L", (1, 90), "< 6")]
DATE_FORMATS = ["%d %b %Y", "%Y-%m-%d", "%d/%m/%Y", "%B %d, %Y", "%d-%m-%Y"]
FONTS = ["helv", "tiro", "cour"]

SPANISH = {
    "Patient name": "Nombre del paciente", "Date of birth": "Fecha de nacimiento",
    "Policy number": "Número de póliza", "Date of admission": "Fecha de ingreso",
    "Date of discharge": "Fecha de alta", "Hospital": "Hospital", "Gender": "Sexo",
    "Consultant": "Médico tratante", "Diagnosis": "Diagnóstico", "Name": "Nombre",
    "ID number": "Número de identificación", "Received from": "Recibido de",
    "Amount": "Importe", "Date": "Fecha", "Claim amount": "Importe reclamado",
}


# --------------------------------------------------------------------------- data

@dataclass
class Person:
    name: str
    dob: date
    gender: str
    policy: str
    id_no: str


@dataclass
class Episode:
    hospital: tuple[str, str]
    admission: date
    discharge: date
    diagnosis: str
    physician: str
    items: list[dict]
    bank: str
    account: str
    bank_code: str

    @property
    def total(self) -> float:
        return round(sum(i["amount"] for i in self.items), 2)


def make_person(rng: random.Random) -> Person:
    return Person(
        name=f"{rng.choice(FIRST)} {rng.choice(LAST)}",
        dob=date(1950, 1, 1) + timedelta(days=rng.randint(0, 20000)),
        gender=rng.choice(["Male", "Female"]),
        policy=f"TST-{rng.randint(100000, 999999)}-{rng.choice('ABCDEFGH')}",
        id_no=f"TST-ID-{rng.randint(1000, 9999)}-{rng.randint(1000, 9999)}",
    )


def make_episode(rng: random.Random, n_items: int | None = None) -> Episode:
    admission = date(2026, 1, 5) + timedelta(days=rng.randint(0, 300))
    stay = rng.randint(1, 8)
    n_items = n_items or rng.randint(4, 8)
    items = []
    for name, lo, hi in rng.sample(BILL_CATALOG, n_items):
        qty = stay if name.startswith(("Room", "Nursing")) else rng.randint(1, 3)
        rate = float(rng.randrange(lo, hi, 50))
        items.append({"name": name, "qty": qty, "rate": rate, "amount": round(qty * rate, 2)})
    return Episode(
        hospital=rng.choice(HOSPITALS),
        admission=admission,
        discharge=admission + timedelta(days=stay),
        diagnosis=rng.choice(DIAGNOSES),
        physician=f"Dr. {rng.choice(FIRST)} {rng.choice(LAST)}",
        items=items,
        bank=rng.choice(BANKS),
        account=f"{rng.randint(10**11, 10**12 - 1)}",
        bank_code=f"TEST0{rng.randint(100000, 999999)}",
    )


def money(x: float) -> str:
    return f"{x:,.2f}"


# --------------------------------------------------------------------------- page model

@dataclass
class PageSpec:
    type: str
    blocks: list[tuple]
    facts: dict = field(default_factory=dict)
    scan: str | None = None  # None, "clean" or "blurry"
    font: str = "helv"
    kv_style: str = "colon"  # colon | columns | boxed
    letterhead: tuple[str, str] | None = None


class Ctx:
    """Everything a page builder needs for one document."""

    def __init__(self, rng, person, episode):
        self.rng, self.p, self.e = rng, person, episode
        self.datefmt = rng.choice(DATE_FORMATS)
        self.font = rng.choice(FONTS)
        self.kv_style = rng.choice(["colon", "columns", "boxed"])
        self.spanish = False

    def d(self, value: date) -> str:
        return value.strftime(self.datefmt)

    def label(self, text: str) -> str:
        return SPANISH.get(text, text) if self.spanish else text

    def page(self, type_, blocks, facts=None, letterhead=True, **kw):
        return PageSpec(type_, blocks, facts or {}, font=self.font, kv_style=self.kv_style,
                        letterhead=self.e.hospital if letterhead else None, **kw)


# --------------------------------------------------------------------------- builders
# Each returns a list of PageSpec for one document of that type.
# `hard` is None for normal documents, or one of: blurry, mixed, missing, lookalike.

def claim_form(c: Ctx, hard=None):
    c.spanish = hard == "mixed"
    p, e = c.p, c.e
    title = c.rng.choice(["HEALTH INSURANCE CLAIM FORM", "Reimbursement Claim Form - Part A", "CLAIM FORM (Hospitalisation)"])
    if c.spanish:
        title = "FORMULARIO DE RECLAMACIÓN / CLAIM FORM"
    show_dob = hard != "missing"
    blocks = [("title", title), ("kv", c.label("Policy number"), p.policy), ("kv", c.label("Patient name"), p.name)]
    if show_dob:
        blocks.append(("kv", c.label("Date of birth"), c.d(p.dob)))
    blocks += [("kv", c.label("Gender"), p.gender), ("kv", c.label("Hospital"), e.hospital[0]),
               ("kv", c.label("Date of admission"), c.d(e.admission)),
               ("kv", c.label("Date of discharge"), c.d(e.discharge)),
               ("kv", c.label("Claim amount"), f"Rs. {money(e.total)}")]
    if hard == "lookalike":
        blocks += [("heading", "Bank details for reimbursement"), ("kv", "Account holder", p.name),
                   ("kv", "Bank", e.bank), ("kv", "Account number", e.account), ("kv", "IFSC", e.bank_code)]
    blocks += [("para", "I declare that the information given in this form is true and complete to the best of my "
                        "knowledge. I agree to provide any further documents the insurer may reasonably require."),
               ("sign", "Signature of insured")]
    facts = {"patient_name": p.name, "policy_number": p.policy}
    if show_dob:
        facts["date_of_birth"] = p.dob
    return [c.page("claim_forms", blocks, facts, letterhead=False)]


def bank_details(c: Ctx, hard=None):
    p, e = c.p, c.e
    if hard == "lookalike":
        blocks = [("title", f"{e.bank.upper()}"), ("kv", "Date", c.d(e.discharge)),
                  ("kv", "Pay", e.hospital[0]), ("kv", "Rupees", f"{money(e.total)} only"),
                  ("kv", "A/c No.", e.account), ("kv", "IFSC", e.bank_code),
                  ("para", "Payment towards hospital bill settlement."), ("sign", p.name)]
    elif c.rng.random() < 0.5 or hard == "missing":
        blocks = [("title", "CANCELLED CHEQUE")]
        if hard != "missing":
            blocks.append(("kv", "Bank", e.bank))
        blocks += [("kv", "Account holder", p.name), ("kv", "Account number", e.account),
                   ("kv", "IFSC", e.bank_code), ("kv", "MICR", f"{c.rng.randint(10**8, 10**9 - 1)}"),
                   ("para", "CANCELLED  CANCELLED  CANCELLED")]
    else:
        blocks = [("title", "Bank Account Details for NEFT"), ("kv", "Name of account holder", p.name),
                  ("kv", "Bank name", e.bank), ("kv", "Branch", "Testville Main"),
                  ("kv", "Account number", e.account), ("kv", "IFSC code", e.bank_code),
                  ("kv", "Account type", c.rng.choice(["Savings", "Current"])), ("sign", "Signature")]
    return [c.page("cheque_or_bank_details", blocks, letterhead=False)]


def identity_document(c: Ctx, hard=None):
    c.spanish = hard == "mixed"
    p = c.p
    insurance_card = c.rng.random() < 0.5 or hard == "lookalike"
    show_dob = hard != "missing"
    facts = {"patient_name": p.name}
    if insurance_card:
        title = "HEALTH INSURANCE E-CARD" if not c.spanish else "TARJETA DE SEGURO MÉDICO / E-CARD"
        blocks = [("title", title), ("kv", c.label("Name"), p.name)]
        if show_dob:
            blocks.append(("kv", c.label("Date of birth"), c.d(p.dob)))
        blocks += [("kv", c.label("Policy number"), p.policy), ("kv", "Valid till", c.d(date(2027, 3, 31)))]
        facts["policy_number"] = p.policy
        if hard == "lookalike":
            blocks += [("heading", "Network hospitals and claim intimation"),
                       ("para", f"Cashless treatment is available at {c.e.hospital[0]}. To raise a claim, submit "
                                "the claim form, discharge summary and itemized bill within 30 days of discharge.")]
    else:
        title = "IDENTITY CARD (SPECIMEN)" if not c.spanish else "TARJETA DE IDENTIDAD (ESPÉCIMEN)"
        blocks = [("title", title), ("kv", c.label("Name"), p.name)]
        if show_dob:
            blocks.append(("kv", c.label("Date of birth"), c.d(p.dob)))
        blocks += [("kv", c.label("Gender"), p.gender), ("kv", c.label("ID number"), p.id_no),
                   ("kv", "Address", "Flat 3, Example Residency, Testville")]
    if show_dob:
        facts["date_of_birth"] = p.dob
    return [c.page("identity_document", blocks, facts, letterhead=False)]


def _bill_table(items, with_qty=True):
    if with_qty:
        return ("table", ["Description", "Qty", "Rate", "Amount"],
                [[i["name"], str(i["qty"]), money(i["rate"]), money(i["amount"])] for i in items])
    return ("table", ["Description", "Amount"], [[i["name"], money(i["amount"])] for i in items])


def itemized_bill(c: Ctx, hard=None, long=False):
    p, e = c.p, c.e
    title = c.rng.choice(["ITEMIZED BILL", "Detailed Hospital Bill", "Final Bill - Itemised"])
    if hard == "lookalike":
        title = "Statement of Charges"
    with_qty = hard != "missing"
    head = [("title", title), ("kv", "Patient name", p.name), ("kv", "Bill no.", f"B-{c.rng.randint(10000, 99999)}"),
            ("kv", "Date of admission", c.d(e.admission)), ("kv", "Date of discharge", c.d(e.discharge))]
    total_line = ("total", f"Total Amount: Rs. {money(e.total)}")
    tail = [total_line]
    if hard == "lookalike":
        tail += [("kv", "Amount paid", f"Rs. {money(e.total)}"), ("kv", "Balance due", "0.00")]
    tail.append(("sign", "Billing executive"))
    item_facts = [{"name": i["name"], "amount": i["amount"]} for i in e.items]
    if long:  # split over two pages, total on the second
        half = len(e.items) // 2
        p1 = c.page("itemized_bill", head + [_bill_table(e.items[:half], with_qty), ("para", "continued on next page")],
                    {"items": item_facts[:half]})
        p2 = c.page("itemized_bill", [("heading", f"Itemized bill (continued) - {p.name}"),
                                      _bill_table(e.items[half:], with_qty)] + tail,
                    {"items": item_facts[half:], "total_amount": e.total})
        return [p1, p2]
    return [c.page("itemized_bill", head + [_bill_table(e.items, with_qty)] + tail,
                   {"items": item_facts, "total_amount": e.total})]


def discharge_summary(c: Ctx, hard=None, long=False):
    c.spanish = hard == "mixed"
    p, e = c.p, c.e
    title = "DISCHARGE SUMMARY" if not c.spanish else "RESUMEN DE ALTA / DISCHARGE SUMMARY"
    if hard == "lookalike":
        title = "Clinical Summary"
    show_dob = c.rng.random() < 0.5
    show_policy = c.rng.random() < 0.4
    blocks = [("title", title), ("kv", c.label("Patient name"), p.name)]
    if show_dob:
        blocks.append(("kv", c.label("Date of birth"), c.d(p.dob)))
    if show_policy:
        blocks.append(("kv", c.label("Policy number"), p.policy))
    blocks += [("kv", c.label("Gender"), p.gender), ("kv", "IP no.", f"IP{c.rng.randint(100000, 999999)}"),
               ("kv", c.label("Date of admission"), c.d(e.admission)),
               ("kv", c.label("Date of discharge"), c.d(e.discharge)),
               ("kv", c.label("Consultant"), e.physician),
               ("heading", c.label("Diagnosis")), ("para", e.diagnosis)]
    history = [("heading", "Presenting complaints"),
               ("para", "Patient presented with fever, body ache and reduced appetite for three days. "
                        "No known drug allergies."),
               ("heading", "Course in hospital"),
               ("para", "Patient was admitted, investigated and managed conservatively with intravenous fluids "
                        "and supportive medication. Patient improved and is stable at discharge.")]
    meds = [("heading", "Medications at discharge")] + [("para", m) for m in c.rng.sample(MEDICINES, 4 if hard == "lookalike" else 3)]
    end = [("heading", "Follow-up"), ("para", "Review in outpatient clinic after 7 days."), ("sign", e.physician)]
    facts = {"patient_name": p.name, "diagnosis": e.diagnosis, "admission_date": e.admission,
             "discharge_date": e.discharge, "physician_name": e.physician}
    if show_dob:
        facts["date_of_birth"] = p.dob
    if show_policy:
        facts["policy_number"] = p.policy
    if long:
        return [c.page("discharge_summary", blocks + history, facts),
                c.page("discharge_summary", [("heading", f"Discharge summary (continued) - {p.name}")] + meds + end)]
    return [c.page("discharge_summary", blocks + history[2:] + meds + end, facts)]


def prescription(c: Ctx, hard=None):
    c.spanish = hard == "mixed"
    p, e = c.p, c.e
    title = "Rx" if not c.spanish else "Receta / Rx"
    blocks = [("title", title), ("kv", c.label("Name"), p.name),
              ("kv", "Age", str(2026 - p.dob.year)), ("kv", c.label("Date"), c.d(e.discharge))]
    if hard == "lookalike":
        blocks += [("kv", c.label("Diagnosis"), e.diagnosis)]
    blocks += [("para", f"{i + 1}. {m} - 1 tablet twice daily x 5 days") for i, m in enumerate(c.rng.sample(MEDICINES, 3))]
    if hard == "lookalike":
        blocks += [("para", "Review after 7 days with reports.")]
    blocks.append(("sign", e.physician))
    return [c.page("prescription", blocks)]


def investigation_report(c: Ctx, hard=None, long=False):
    p, e = c.p, c.e
    title = c.rng.choice(["LABORATORY REPORT", "Investigation Report - Haematology & Biochemistry", "Lab Test Results"])
    with_range = hard != "missing"
    tests = c.rng.sample(LAB_TESTS, 5 if not long else 7)
    rows = []
    for name, unit, (lo, hi), ref in tests:
        val = round(c.rng.uniform(lo, hi), 1)
        rows.append([name, f"{val:g}", unit] + ([ref] if with_range else []))
    headers = ["Test", "Result", "Units"] + (["Reference range"] if with_range else [])
    head = [("title", title), ("kv", "Patient name", p.name), ("kv", "Sample collected", c.d(e.admission)),
            ("kv", "Referred by", e.physician)]
    extra = []
    if hard == "lookalike":
        extra = [("heading", "Summary of findings"),
                 ("para", f"Findings are consistent with the clinical impression of {e.diagnosis.lower()}. "
                          "Correlate clinically.")]
    end = [("sign", "Pathologist")]
    if long:
        return [c.page("investigation_report", head + [("table", headers, rows[:4])]),
                c.page("investigation_report", [("heading", f"Report continued - {p.name}"),
                                                ("table", headers, rows[4:])] + extra + end)]
    return [c.page("investigation_report", head + [("table", headers, rows)] + extra + end)]


def cash_receipt(c: Ctx, hard=None):
    c.spanish = hard == "mixed"
    p, e = c.p, c.e
    amount = round(e.total * c.rng.choice([0.3, 0.5, 1.0]), 2)
    title = c.rng.choice(["CASH RECEIPT", "Payment Receipt", "Receipt"]) if not c.spanish else "RECIBO DE PAGO / RECEIPT"
    blocks = [("title", title), ("kv", "Receipt no.", f"R-{c.rng.randint(1000, 9999)}"),
              ("kv", c.label("Date"), c.d(e.discharge)), ("kv", c.label("Received from"), p.name),
              ("kv", c.label("Amount"), f"Rs. {money(amount)}"), ("kv", "Mode", "Cash")]
    if hard == "lookalike":
        blocks += [_bill_table(e.items[:3], with_qty=False)]
    blocks += [("para", "Received with thanks towards hospital charges."), ("sign", "Cashier")]
    return [c.page("cash_receipt", blocks)]


def other(c: Ctx, hard=None):
    e = c.e
    kind = c.rng.choice(["blank", "visiting", "terms", "cover"]) if hard is None else hard
    if kind == "lookalike":  # a tariff card lists prices but is not a bill
        rows = [[name, money(float(lo))] for name, lo, _ in BILL_CATALOG[:8]]
        blocks = [("title", "Hospital Tariff Card 2026"), ("para", "Indicative charges. Actual charges may vary."),
                  ("table", ["Service", "Starting from"], rows)]
    elif kind == "blank":
        blocks = [("para", "This page is intentionally left blank.")]
    elif kind == "visiting":
        blocks = [("title", "Visiting Hours"), ("para", "General wards: 4 pm to 7 pm. ICU: one visitor at a time, "
                                                        "11 am to 12 noon. Please carry your visitor pass.")]
    elif kind == "terms":
        blocks = [("title", "General Terms"), ("para", "Patients are requested to keep valuables at home. "
                                                       "The hospital is not responsible for loss of personal belongings. "
                                                       "Smoking is prohibited on the premises.")]
    else:
        blocks = [("title", "Covering Letter"), ("para", "To the Claims Department. Please find enclosed the documents "
                                                         "for my hospitalisation claim. Kindly process at the earliest."),
                  ("sign", c.p.name)]
    return [c.page("other", blocks, letterhead=kind in ("visiting", "terms", "lookalike"))]


BUILDERS = {
    "claim_forms": claim_form, "cheque_or_bank_details": bank_details, "identity_document": identity_document,
    "itemized_bill": itemized_bill, "discharge_summary": discharge_summary, "prescription": prescription,
    "investigation_report": investigation_report, "cash_receipt": cash_receipt, "other": other,
}
# Second hard case per type: mixed language where the type carries labelled fields, else missing fields.
SECOND_HARD = {
    "claim_forms": "mixed", "identity_document": "mixed", "discharge_summary": "mixed", "prescription": "mixed",
    "cash_receipt": "mixed", "cheque_or_bank_details": "missing", "itemized_bill": "missing",
    "investigation_report": "missing", "other": "blank",
}
LONG_OK = {"itemized_bill", "discharge_summary", "investigation_report"}


# --------------------------------------------------------------------------- rendering

def _draw(page, spec: PageSpec, rng: random.Random):
    font, x, y = spec.font, 56, 60
    size = 10.5 if font != "cour" else 9.5
    if spec.letterhead:
        name, addr = spec.letterhead
        page.insert_text((x, y), name, fontname=font, fontsize=15)
        page.insert_text((x, y + 15), addr, fontname=font, fontsize=8.5)
        page.draw_line((x, y + 22), (W - x, y + 22), width=0.8)
        y += 46
    for block in spec.blocks:
        kind = block[0]
        if y > H - 60:
            break
        if kind == "title":
            page.insert_text((x, y), block[1], fontname=font, fontsize=14)
            y += 26
        elif kind == "heading":
            y += 4
            page.insert_text((x, y), block[1], fontname=font, fontsize=11.5)
            y += 17
        elif kind == "kv":
            _, label, value = block
            if spec.kv_style == "columns":
                page.insert_text((x, y), label, fontname=font, fontsize=size)
                page.insert_text((x + 190, y), value, fontname=font, fontsize=size)
            elif spec.kv_style == "boxed":
                page.insert_text((x, y), label, fontname=font, fontsize=size - 1)
                page.draw_rect(pymupdf.Rect(x + 190, y - 11, W - x, y + 4), width=0.5)
                page.insert_text((x + 194, y), value, fontname=font, fontsize=size)
            else:
                page.insert_text((x, y), f"{label}: {value}", fontname=font, fontsize=size)
            y += 18
        elif kind == "para":
            for line in textwrap.wrap(block[1], 88 if font != "cour" else 78):
                page.insert_text((x, y), line, fontname=font, fontsize=size)
                y += 14
            y += 4
        elif kind == "table":
            _, headers, rows = block
            cols = [x] + [x + 230 + i * ((W - 2 * x - 230) // max(1, len(headers) - 1)) for i in range(len(headers) - 1)]
            page.draw_line((x, y - 11), (W - x, y - 11), width=0.5)
            for cx, h in zip(cols, headers):
                page.insert_text((cx, y), h, fontname=font, fontsize=size)
            y += 6
            page.draw_line((x, y), (W - x, y), width=0.5)
            y += 13
            for row in rows:
                for cx, cell in zip(cols, row):
                    page.insert_text((cx, y), cell, fontname=font, fontsize=size - 0.5)
                y += 15
            page.draw_line((x, y - 9), (W - x, y - 9), width=0.5)
            y += 8
        elif kind == "total":
            page.insert_text((x + 230, y), block[1], fontname=font, fontsize=size + 1)
            y += 20
        elif kind == "sign":
            y += 24
            page.insert_text((W - x - 170, y), block[1], fontname=font, fontsize=size)
            y += 18


def _scan(text_page, rng: random.Random, blurry: bool) -> bytes:
    """Rasterise a page the way a phone or office scanner would."""
    pix = text_page.get_pixmap(dpi=130, colorspace=pymupdf.csGRAY)
    img = Image.frombytes("L", (pix.width, pix.height), pix.samples)
    img = img.rotate(rng.uniform(-1.5, 1.5), fillcolor=255, resample=Image.BICUBIC)
    if blurry:
        img = img.filter(ImageFilter.GaussianBlur(radius=rng.uniform(0.9, 1.3)))
    draw = ImageDraw.Draw(img)
    for _ in range(600 if blurry else 150):  # speckle noise from the seeded rng
        px, py = rng.randrange(img.width), rng.randrange(img.height)
        draw.point((px, py), fill=rng.randint(60, 200))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=60 if blurry else 75)
    return buf.getvalue()


def render(specs: list[PageSpec], rng: random.Random) -> bytes:
    doc = pymupdf.open()
    for spec in specs:
        page = doc.new_page(width=W, height=H)
        if spec.scan:
            scratch = pymupdf.open()
            sp = scratch.new_page(width=W, height=H)
            _draw(sp, spec, rng)
            page.insert_image(page.rect, stream=_scan(sp, rng, spec.scan == "blurry"))
            scratch.close()
        else:
            _draw(page, spec, rng)
    doc.set_metadata({})
    data = doc.tobytes(garbage=3, deflate=True, no_new_id=True)
    doc.close()
    return data


# --------------------------------------------------------------------------- labels

def _iso(v):
    return v.isoformat() if isinstance(v, date) else v


def expected_for(specs: list[PageSpec]) -> dict:
    """Assemble each agent's expected output from facts printed on the pages it reads."""
    out = {}
    id_pages = [s for s in specs if s.type in AGENT_PAGE_TYPES["id"]]
    if id_pages:
        out["id"] = {k: None for k in ("patient_name", "date_of_birth", "policy_number")}
        for s in id_pages:
            for k in out["id"]:
                if k in s.facts and out["id"][k] is None:
                    out["id"][k] = _iso(s.facts[k])
    else:
        out["id"] = None
    ds_pages = [s for s in specs if s.type in AGENT_PAGE_TYPES["discharge"]]
    if ds_pages:
        out["discharge"] = {k: None for k in ("diagnosis", "admission_date", "discharge_date", "physician_name")}
        for s in ds_pages:
            for k in out["discharge"]:
                if k in s.facts and out["discharge"][k] is None:
                    out["discharge"][k] = _iso(s.facts[k])
    else:
        out["discharge"] = None
    bill_pages = [s for s in specs if s.type in AGENT_PAGE_TYPES["bill"]]
    if bill_pages:
        items, total = [], None
        for s in bill_pages:
            items += s.facts.get("items", [])
            total = s.facts.get("total_amount", total)
        out["bill"] = {"items": items, "total_amount": total}
    else:
        out["bill"] = None
    return out


@dataclass
class DocPlan:
    doc_id: str
    description: str
    tags: list[str]
    specs: list[PageSpec]
    smoke: bool = False
    review_expected: dict | None = None  # stress split only


def _single(rng, doc_type, hard, long=False, scan=None) -> list[PageSpec]:
    ctx = Ctx(rng, make_person(rng), make_episode(rng, 14 if long and doc_type == "itemized_bill" else None))
    builder = BUILDERS[doc_type]
    kwargs = {"long": True} if long else {}
    specs = builder(ctx, None if hard in ("blurry",) else hard, **kwargs)
    if hard == "blurry":
        for s in specs:
            s.scan = "blurry"
    elif scan:
        for s in specs:
            s.scan = scan
    return specs


def _bundle(rng, n_pages_target: int, scanned_types=()) -> list[PageSpec]:
    """A realistic claim file: several documents for one patient in one PDF.

    Filler pages (cover letter, notices, blanks) go right after the claim form,
    and the discharge summary and itemized bill come last. In bundles longer
    than 10 pages the documents the extraction agents need therefore sit past
    page 10, so a pipeline that ignores later pages is caught by the eval
    instead of being rewarded for dumping them into "other".
    """
    ctx = Ctx(rng, make_person(rng), make_episode(rng))
    order = ["claim_forms", "other", "identity_document", "prescription", "investigation_report",
             "cheque_or_bank_details", "cash_receipt", "discharge_summary", "itemized_bill"]
    parts = []
    budget = n_pages_target - len(order)  # spare pages for multi-page documents
    for t in order:
        long = t in LONG_OK and budget > 0
        builder = BUILDERS[t]
        ctx.spanish = False
        part = builder(ctx, None, long=True) if long else builder(ctx, None)
        budget -= len(part) - 1
        for s in part:
            if t in scanned_types:
                s.scan = "clean"
        parts.append(part)
    n = sum(len(p) for p in parts)
    while n < n_pages_target:  # pad with more filler after the cover pages
        parts[1] += other(ctx, rng.choice(["blank", "visiting", "terms"]))
        n += 1
    return [s for part in parts for s in part]


def _in_smoke(doc_type: str, case_index: int) -> bool:
    """15-document smoke subset: 13 single documents here plus 2 bundles."""
    return (case_index == 0) or (case_index == 4 and doc_type in DOC_TYPES[:3]) or (case_index == 6 and doc_type == "cash_receipt")


def plan_golden(seed: int) -> list[DocPlan]:
    rng = random.Random(seed)
    plans, n = [], 0
    for doc_type in DOC_TYPES:
        cases = [(None, False), (None, doc_type in LONG_OK), (None, False), ("scan_clean", False),
                 ("blurry", False), (SECOND_HARD[doc_type], False), ("lookalike", False)]
        for i, (hard, long) in enumerate(cases):
            n += 1
            scan = "clean" if hard == "scan_clean" else None
            specs = _single(random.Random(rng.random()), doc_type,
                            None if hard == "scan_clean" else hard, long=long, scan=scan)
            tags = ["normal"] if hard is None else ["hard", hard]
            if long:
                tags.append("multi_page")
            desc = f"{doc_type}, {len(specs)} page(s)" + (f", hard case: {hard}" if hard else "")
            plans.append(DocPlan(f"g{n:03d}", desc, tags, specs, smoke=_in_smoke(doc_type, i)))
    for pages, scanned in [(8, ()), (9, ("identity_document",)), (11, ()), (14, ("claim_forms", "cash_receipt"))]:
        n += 1
        specs = _bundle(random.Random(rng.random()), pages, scanned)
        tags = ["bundle"] + (["scanned_pages"] if scanned else []) + (["over_10_pages"] if len(specs) > 10 else [])
        plans.append(DocPlan(f"g{n:03d}", f"claim bundle, {len(specs)} pages", tags, specs, smoke=pages in (8, 14)))
    return plans


def plan_holdout(seed: int) -> list[DocPlan]:
    rng = random.Random(seed)
    plans = []
    hard_cycle = [None, "blurry", "lookalike", None, "scan_clean", None, "lookalike", None, "blurry"]
    for i, doc_type in enumerate(DOC_TYPES):
        hard = hard_cycle[i]
        specs = _single(random.Random(rng.random()), doc_type, None if hard == "scan_clean" else hard,
                        scan="clean" if hard == "scan_clean" else None)
        plans.append(DocPlan(f"h{i + 1:03d}", f"{doc_type}" + (f", hard case: {hard}" if hard else ""),
                             ["normal"] if hard is None else ["hard", hard], specs))
    for j, doc_type in enumerate(["itemized_bill", "discharge_summary", "claim_forms", "investigation_report", "identity_document"]):
        hard = [None, "mixed", "missing", None, "missing"][j]
        long = doc_type in LONG_OK and hard is None
        specs = _single(random.Random(rng.random()), doc_type, hard, long=long)
        plans.append(DocPlan(f"h{len(plans) + 1:03d}", f"{doc_type}, {len(specs)} page(s)" + (f", hard case: {hard}" if hard else ""),
                             (["hard", hard] if hard else ["normal"]) + (["multi_page"] if long else []), specs))
    specs = _bundle(random.Random(rng.random()), 12, ("discharge_summary",))
    plans.append(DocPlan(f"h{len(plans) + 1:03d}", f"claim bundle, {len(specs)} pages", ["bundle", "over_10_pages", "scanned_pages"], specs))
    return plans


# --------------------------------------------------------------------------- stress split
# Documents with a deliberate inconsistency printed on them. Labels still expect
# exactly what is printed; "review_expected" says which fields the pipeline's
# needs_review list should flag and which cross-checks should fail.

def _replace_block(spec: PageSpec, kind: str, new: tuple | None):
    for i, b in enumerate(spec.blocks):
        if b[0] == kind:
            if new is None:
                del spec.blocks[i]
            else:
                spec.blocks[i] = new
            return
    raise ValueError(f"no {kind} block")


def _stress_case(rng, fault: str):
    """(specs, description, review_expected) for one stress document."""
    person, episode = make_person(rng), make_episode(rng)
    ctx = Ctx(rng, person, episode)
    flags, fails = [], []
    if fault == "line_arithmetic":
        k = rng.randrange(len(episode.items))
        item = episode.items[k]
        item["amount"] = round((item["qty"] + 1) * item["rate"], 2)  # one unit too many; total still adds up
        specs = itemized_bill(ctx)
        desc = f"itemized bill, line {k + 1} amount is not qty x rate"
        flags, fails = [f"itemized_bill.items[{k}]"], ["bill_line_qty_times_rate"]
    elif fault in ("total_mismatch", "missing_total", "clean_bill"):
        specs = itemized_bill(ctx)
        if fault == "total_mismatch":
            big = max(i["amount"] for i in episode.items)
            how, total = rng.choice([("a line counted twice", episode.total + big),
                                     ("a line left out", episode.total - big),
                                     ("off by 1,000", episode.total + 1000.0)])
            total = round(total, 2)
            _replace_block(specs[0], "total", ("total", f"Total Amount: Rs. {money(total)}"))
            specs[0].facts["total_amount"] = total
            desc = f"itemized bill, printed total is wrong ({how})"
            flags, fails = ["itemized_bill.total_amount"], ["bill_items_sum_to_total"]
        elif fault == "missing_total":
            _replace_block(specs[0], "total", None)
            specs[0].facts.pop("total_amount")
            desc = "itemized bill with no total printed"
            flags = ["itemized_bill.total_amount"]
        else:
            desc = "itemized bill, consistent (control)"
    elif fault == "dates_reversed":
        stay = (episode.discharge - episode.admission).days
        episode.discharge = episode.admission - timedelta(days=stay)
        specs = discharge_summary(ctx)
        desc = "discharge summary, discharge date before admission date"
        flags = ["discharge_summary.admission_date", "discharge_summary.discharge_date"]
        fails = ["discharge_not_before_admission"]
    elif fault == "missing_diagnosis":
        specs = discharge_summary(ctx)
        blocks = specs[0].blocks
        i = blocks.index(("heading", ctx.label("Diagnosis")))
        del blocks[i:i + 2]
        specs[0].facts.pop("diagnosis")
        desc = "discharge summary with no diagnosis printed"
        flags = ["discharge_summary.diagnosis"]
    elif fault == "clean_discharge":
        specs = discharge_summary(ctx)
        desc = "discharge summary, consistent (control)"
    elif fault in ("birth_after_admission", "clean_id_and_discharge"):
        if fault == "birth_after_admission":
            person.dob = episode.admission + timedelta(days=rng.randint(30, 300))
            desc = "ID card and discharge summary, date of birth after admission"
            flags, fails = ["id.date_of_birth"], ["birth_before_admission"]
        else:
            desc = "ID card and discharge summary, consistent (control)"
        specs = identity_document(ctx) + discharge_summary(ctx)
    else:
        raise ValueError(fault)
    return specs, desc, {"flags": flags, "checks_fail": fails}


STRESS_CASES = [("total_mismatch", 4), ("line_arithmetic", 4), ("dates_reversed", 4), ("birth_after_admission", 3),
                ("missing_total", 3), ("missing_diagnosis", 3),
                ("clean_bill", 2), ("clean_discharge", 2), ("clean_id_and_discharge", 2)]


def plan_stress(seed: int) -> list[DocPlan]:
    rng = random.Random(seed)
    plans = []
    for fault, count in STRESS_CASES:
        for _ in range(count):
            specs, desc, review = _stress_case(random.Random(rng.random()), fault)
            tags = ["stress", fault] if not fault.startswith("clean") else ["stress", "control"]
            plans.append(DocPlan(f"s{len(plans) + 1:03d}", desc, tags, specs, review_expected=review))
    return plans


def write_split(plans: list[DocPlan], split: str, seed: int, out_root: Path) -> None:
    out = out_root / split
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    manifest = []
    for i, plan in enumerate(plans):
        folder = out / plan.doc_id
        folder.mkdir()
        (folder / "document.pdf").write_bytes(render(plan.specs, random.Random(seed * 1000 + i)))
        label = {
            "id": plan.doc_id,
            "split": split,
            "label_version": LABEL_VERSION,
            "description": plan.description,
            "tags": plan.tags,
            "smoke": plan.smoke,
            "pages": [{"page": n, "type": s.type, "scanned": s.scan or "no"} for n, s in enumerate(plan.specs)],
            "expected": expected_for(plan.specs),
        }
        if plan.review_expected is not None:
            label["review_expected"] = plan.review_expected
        (folder / "label.json").write_text(json.dumps(label, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        manifest.append({"id": plan.doc_id, "description": plan.description, "tags": plan.tags, "smoke": plan.smoke})
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


SPLITS = {"golden": (plan_golden, GOLDEN_SEED), "holdout": (plan_holdout, HOLDOUT_SEED),
          "stress": (plan_stress, STRESS_SEED)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=ROOT)
    ap.add_argument("--splits", nargs="+", choices=list(SPLITS), default=list(SPLITS))
    args = ap.parse_args(argv)
    for split in args.splits:
        plan, seed = SPLITS[split]
        write_split(plan(seed), split, seed, args.out)
        print(f"wrote {args.out / split}")


if __name__ == "__main__":
    main()
