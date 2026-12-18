"""Non-LLM checks on extracted data, and the needs_review list.

Three independent signals mark a field for human review:
  - a cross-check fails (amounts do not add up, dates out of order),
  - the value is not found in the source pages (possible invention),
  - the model's own token confidence is below REVIEW_CONFIDENCE_THRESHOLD.
A required field that is missing, or an agent that failed, is flagged too.
"""

import re
from collections import defaultdict
from datetime import date, datetime

DATE_FORMATS = ["%Y-%m-%d", "%d %b %Y", "%d %B %Y", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y",
                "%B %d, %Y", "%b %d, %Y", "%d %b, %Y", "%Y/%m/%d"]

# Fields a claim cannot be assessed without, when the agent that extracts them ran.
REQUIRED = {
    "id": ["patient_name"],
    "discharge_summary": ["diagnosis", "admission_date", "discharge_date"],
    "itemized_bill": ["total_amount"],
}


def parse_date(value) -> date | None:
    """Day-first, as on Indian hospital paperwork. None if it cannot be read."""
    if not isinstance(value, str):
        return None
    s = re.sub(r"\s+", " ", value).strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def _check(name, status, fields=(), detail=""):
    return {"name": name, "status": status, "fields": list(fields), "detail": detail}


def run_checks(extracted: dict, today: date | None = None) -> list[dict]:
    """Arithmetic and date checks. Status is pass, fail, or skipped (inputs missing)."""
    today = today or date.today()
    bill = extracted.get("itemized_bill") or {}
    dis = extracted.get("discharge_summary") or {}
    ident = extracted.get("id") or {}
    checks = []

    items = bill.get("items") or []
    total = bill.get("total_amount")
    amounts = [i.get("amount") for i in items]
    if total is None or not items or any(a is None for a in amounts):
        checks.append(_check("bill_items_sum_to_total", "skipped", detail="total or an item amount is missing"))
    else:
        s = round(sum(amounts), 2)
        ok = abs(s - total) <= 1.0  # rupee round-off only; a missing small line must still fail
        checks.append(_check("bill_items_sum_to_total", "pass" if ok else "fail", ["itemized_bill.total_amount"],
                             f"items sum to {s:.2f}, total is {total:.2f}"))

    for k, item in enumerate(items):
        q, r, a = item.get("qty"), item.get("rate"), item.get("amount")
        if None in (q, r, a):
            continue
        ok = abs(q * r - a) <= max(0.5, 0.01 * abs(a))
        if not ok:
            checks.append(_check("bill_line_qty_times_rate", "fail", [f"itemized_bill.items[{k}]"],
                                 f"{q:g} x {r:.2f} = {q * r:.2f}, amount is {a:.2f}"))
    if items and not any(c["name"] == "bill_line_qty_times_rate" for c in checks):
        checks.append(_check("bill_line_qty_times_rate", "pass"))

    adm, dis_d = parse_date(dis.get("admission_date")), parse_date(dis.get("discharge_date"))
    if adm and dis_d:
        checks.append(_check("discharge_not_before_admission", "pass" if dis_d >= adm else "fail",
                             ["discharge_summary.admission_date", "discharge_summary.discharge_date"],
                             f"admitted {adm.isoformat()}, discharged {dis_d.isoformat()}"))
    else:
        checks.append(_check("discharge_not_before_admission", "skipped", detail="a date is missing or unreadable"))

    dob = parse_date(ident.get("date_of_birth"))
    if dob:
        later = [d for d in (adm, today) if d]
        ok = all(dob < d for d in later)
        checks.append(_check("birth_before_admission", "pass" if ok else "fail", ["id.date_of_birth"],
                             f"born {dob.isoformat()}"))
    else:
        checks.append(_check("birth_before_admission", "skipped", detail="date of birth missing or unreadable"))
    return checks


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.casefold()).strip()


def _numbers(text: str) -> set[float]:
    return {round(float(n.replace(",", "")), 2) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}


def in_source(value, source: str) -> bool:
    """Is the value printed in the source text? Numbers ignore thousands separators."""
    if isinstance(value, bool) or value is None:
        return True
    if isinstance(value, (int, float)):
        return round(float(value), 2) in _numbers(source)
    return _norm(str(value)).strip(" .,:;") in _norm(source)


def _leaves(prefix: str, data: dict):
    """(path, value) for scalar fields and for each bill item as a whole."""
    for key, value in data.items():
        if isinstance(value, list):
            for k, item in enumerate(value):
                yield f"{key}[{k}]", item
        else:
            yield key, value


def build_review(extracted: dict, sources: dict, confidence: dict, failed: list[str], threshold: float,
                 today: date | None = None) -> dict:
    """The "review" part of the result.

    extracted:  {"id": {...} | None, ...}
    sources:    {"id": text of the pages that agent read, ...}
    confidence: {"id": {"patient_name": 0.99, "items[0].amount": ...}, ...}
    failed:     result keys of agents that ran and produced nothing valid
    """
    checks = run_checks(extracted, today)
    reasons = defaultdict(list)
    for out in failed:
        reasons[out].append("extraction_failed")
    for c in checks:
        if c["status"] == "fail":
            for f in c["fields"]:
                reasons[f].append(f"check_failed:{c['name']}")

    flat_conf = {}
    for out, data in extracted.items():
        if data is None:
            continue
        conf = confidence.get(out, {})
        for path, c in conf.items():
            flat_conf[f"{out}.{path}"] = c
        for field in REQUIRED.get(out, []):
            if data.get(field) is None:
                reasons[f"{out}.{field}"].append("missing")
        source = sources.get(out, "")
        for path, value in _leaves(out, data):
            full = f"{out}.{path}"
            if isinstance(value, dict):  # a bill line: its amount must be printed
                if value.get("amount") is not None and not in_source(value["amount"], source):
                    reasons[full].append("not_in_source")
            elif value is not None and not in_source(value, source):
                reasons[full].append("not_in_source")
            c = conf.get(path)
            if value is not None and c is not None and c < threshold:
                reasons[full].append("low_confidence")

    return {
        "needs_review": [{"field": f, "reasons": r} for f, r in sorted(reasons.items())],
        "checks": checks,
        "confidence": flat_conf,
    }
