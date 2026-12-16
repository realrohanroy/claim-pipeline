import pytest

from evals import normalize as n


@pytest.mark.parametrize("raw,expected", [
    ("2026-03-18", "2026-03-18"), ("18 Mar 2026", "2026-03-18"), ("18/03/2026", "2026-03-18"),
    ("March 18, 2026", "2026-03-18"), ("18-03-2026", "2026-03-18"), (" 18 March 2026 ", "2026-03-18"),
    ("next tuesday", "next tuesday"), (None, None), ("N/A", None), ("", None),
])
def test_date(raw, expected):
    assert n.date(raw) == expected


@pytest.mark.parametrize("raw,expected", [
    (1200, 1200.0), (1200.004, 1200.0), ("1,200.50", 1200.5), ("Rs. 45,500.00", 45500.0), ("₹ 300", 300.0),
    ("INR 99 only", 99.0), ("twelve", "twelve"), (None, None), ("null", None), (True, "True"),
])
def test_amount(raw, expected):
    assert n.amount(raw) == expected


@pytest.mark.parametrize("raw,expected", [
    ("Dr. Riya Rookwell", "riya rookwell"), ("  RIYA   ROOKWELL ", "riya rookwell"),
    ("Mrs Asha Oakhaven", "asha oakhaven"), ("O'Neil", "oneil"), (None, None),
])
def test_name(raw, expected):
    assert n.name(raw) == expected


def test_ident_and_text():
    assert n.ident(" tst-123 456-a ") == "TST-123456-A"
    assert n.text("Acute appendicitis.") == "acute appendicitis"


def test_normalize_dispatches_by_field():
    assert n.normalize("discharge_date", "21 Jun 2026") == "2026-06-21"
    assert n.normalize("total_amount", "1,000") == 1000.0
    assert n.normalize("unknown_field", "Some Text!") == "some text"


def test_fuzzy_equal():
    assert n.fuzzy_equal("right ureteric calculus", "right ureteric calculi")
    assert not n.fuzzy_equal("dengue fever", "acute bronchitis")
    assert n.fuzzy_equal(None, None) and not n.fuzzy_equal("x", None)
