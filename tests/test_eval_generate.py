import json
import random
import re

import pymupdf
import pytest

from app.schemas import AGENT_PAGE_TYPES, DOC_TYPES
from evals import generate

GOLDEN = generate.ROOT / "golden"


@pytest.fixture(scope="module")
def labels():
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(GOLDEN.glob("*/label.json"))]


def test_committed_golden_set_matches_generator(tmp_path):
    """The committed files must be exactly what the seeded generator produces."""
    generate.write_split(generate.plan_golden(generate.GOLDEN_SEED), "golden", generate.GOLDEN_SEED, tmp_path)
    for fresh in sorted((tmp_path / "golden").glob("*/label.json")):
        committed = GOLDEN / fresh.parent.name / "label.json"
        assert json.loads(fresh.read_text(encoding="utf-8")) == json.loads(committed.read_text(encoding="utf-8"))


def test_coverage_of_types_and_hard_cases(labels):
    assert len(labels) >= 60
    for t in DOC_TYPES:
        docs = [l for l in labels if all(p["type"] == t for p in l["pages"])]
        assert len(docs) >= 6, t
        assert sum("hard" in l["tags"] for l in docs) >= 2, t
    assert sum(p["scanned"] != "no" for l in labels for p in l["pages"]) >= 3
    assert any(len(l["pages"]) > 10 for l in labels)
    assert sum(l["smoke"] for l in labels) == 15


def test_expected_outputs_only_for_agents_with_pages(labels):
    for l in labels:
        types = {p["type"] for p in l["pages"]}
        for agent, page_types in AGENT_PAGE_TYPES.items():
            assert (l["expected"][agent] is not None) == bool(types & set(page_types)), (l["id"], agent)


def test_bill_totals_match_items(labels):
    for l in labels:
        bill = l["expected"]["bill"]
        if bill and bill["total_amount"] is not None:
            assert sum(i["amount"] for i in bill["items"]) == pytest.approx(bill["total_amount"]), l["id"]


def test_pdf_pages_match_labels(labels):
    for l in labels[:20] + labels[-4:]:
        doc = pymupdf.open(GOLDEN / l["id"] / "document.pdf")
        assert doc.page_count == len(l["pages"]), l["id"]
        for page, meta in zip(doc, l["pages"]):
            has_text = bool(page.get_text().strip())
            assert has_text == (meta["scanned"] == "no"), (l["id"], meta)


def test_fictional_markers(labels):
    for l in labels:
        ident = l["expected"]["id"]
        if ident and ident["policy_number"]:
            assert ident["policy_number"].startswith("TST-")
        if ident:
            assert ident["patient_name"].split()[-1] in generate.LAST


def test_generation_is_deterministic():
    a = generate.render(generate.plan_golden(generate.GOLDEN_SEED)[4].specs, random.Random(1))
    b = generate.render(generate.plan_golden(generate.GOLDEN_SEED)[4].specs, random.Random(1))
    assert a == b


def test_long_bundles_put_extractable_pages_after_page_10():
    """Guards against a set that cannot catch a pipeline which ignores pages 11+."""
    long_bundles = []
    for split in ("golden", "holdout"):
        for p in sorted((generate.ROOT / split).glob("*/label.json")):
            label = json.loads(p.read_text(encoding="utf-8"))
            if len(label["pages"]) > 10:
                long_bundles.append(label)
    assert long_bundles
    extractable = set(AGENT_PAGE_TYPES["bill"]) | set(AGENT_PAGE_TYPES["discharge"])
    for label in long_bundles:
        late = {p["type"] for p in label["pages"][10:]}
        assert late & extractable, label["id"]


def test_review_checklist_is_current():
    from evals import review_checklist
    assert (generate.ROOT / "LABEL_REVIEW.md").read_text(encoding="utf-8") == review_checklist.build()
