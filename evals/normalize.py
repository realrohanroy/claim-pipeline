"""Normalise extracted values before comparing them with labels.

Dates become ISO strings, amounts become floats, names are lowercased with
punctuation and honorifics removed. A value that cannot be normalised is
returned in a cleaned raw form, so it still compares unequal instead of being
silently dropped. Ambiguous numeric dates are read day-first (dd/mm/yyyy),
which matches the generator and Indian hospital paperwork.
"""

import re
from datetime import datetime
from difflib import SequenceMatcher

NULLISH = {"", "null", "none", "n/a", "na", "not available", "not found", "-", "unknown"}
DATE_FORMATS = ["%Y-%m-%d", "%d %b %Y", "%d %B %Y", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y",
                "%B %d, %Y", "%b %d, %Y", "%d %b, %Y", "%Y/%m/%d"]
HONORIFICS = re.compile(r"^(dr|mr|mrs|ms|miss|prof)\.?\s+", re.IGNORECASE)

FIELD_KINDS = {
    "patient_name": "name",
    "physician_name": "name",
    "date_of_birth": "date",
    "admission_date": "date",
    "discharge_date": "date",
    "policy_number": "ident",
    "diagnosis": "text",
    "total_amount": "amount",
}


def is_null(value) -> bool:
    return value is None or (isinstance(value, str) and value.strip().lower() in NULLISH)


def _collapse(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def name(value):
    if is_null(value):
        return None
    s = _collapse(str(value))
    s = HONORIFICS.sub("", s)
    s = re.sub(r"[^\w\s]", "", s.lower())
    return _collapse(s) or None


def date(value):
    if is_null(value):
        return None
    s = _collapse(str(value))
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            continue
    return s.lower()


def amount(value):
    if is_null(value):
        return None
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, (int, float)):
        return round(float(value), 2)
    s = re.sub(r"(?i)\b(rs|inr|only)\b\.?|₹|,|\s", "", str(value))
    try:
        return round(float(s), 2)
    except ValueError:
        return str(value).strip().lower()


def ident(value):
    if is_null(value):
        return None
    return re.sub(r"\s+", "", str(value)).upper()


def text(value):
    if is_null(value):
        return None
    return _collapse(re.sub(r"[^\w\s]", " ", str(value).lower())) or None


NORMALIZERS = {"name": name, "date": date, "amount": amount, "ident": ident, "text": text}


def normalize(field: str, value):
    return NORMALIZERS[FIELD_KINDS.get(field, "text")](value)


def fuzzy_equal(a, b, threshold: float = 0.85) -> bool:
    """Lenient match for free-text fields, on already-normalised strings."""
    if a is None or b is None:
        return a is b
    return SequenceMatcher(None, str(a), str(b)).ratio() >= threshold
