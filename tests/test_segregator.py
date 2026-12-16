import json

import pytest

from services.llm_segregator import CATEGORIES, llm_segregator


def _pages(n):
    return [{"page_number": i, "text": f"text of page {i}"} for i in range(n)]


def test_returns_every_category(fake_llm):
    fake_llm.responses["segregator"] = {"claim_forms": [0], "itemized_bill": [1]}
    result = llm_segregator(_pages(2))
    assert set(result) == set(CATEGORIES)
    assert result["claim_forms"] == [0]
    assert result["itemized_bill"] == [1]


def test_strips_markdown_fences(fake_llm):
    body = json.dumps({"discharge_summary": [0]})
    fake_llm.responses["segregator"] = "```json\n" + body + "\n```"
    assert llm_segregator(_pages(1))["discharge_summary"] == [0]


def test_unclassified_pages_land_in_other(fake_llm):
    fake_llm.responses["segregator"] = {"claim_forms": [0]}
    result = llm_segregator(_pages(3))
    assert sorted(result["other"]) == [1, 2]


def test_unknown_categories_are_ignored(fake_llm):
    fake_llm.responses["segregator"] = {"claim_forms": [0], "made_up": [1]}
    result = llm_segregator(_pages(2))
    assert "made_up" not in result
    assert result["other"] == [1]


def test_invalid_json_sends_batch_pages_to_other(fake_llm):
    fake_llm.responses["segregator"] = "not json at all"
    result = llm_segregator(_pages(2))
    assert result["other"] == [0, 1]  # no page disappears
    assert sum(len(v) for v in result.values()) == 2


def test_page_numbers_outside_batch_or_duplicated_are_dropped(fake_llm):
    fake_llm.responses["segregator"] = {"claim_forms": [0, 0, "1", 99, True], "itemized_bill": [0, 1]}
    result = llm_segregator(_pages(2))
    assert result["claim_forms"] == [0]
    assert result["itemized_bill"] == [1]
    assert result["other"] == []


def test_each_page_gets_a_token_budget(fake_llm, monkeypatch):
    monkeypatch.setenv("SEGREGATOR_PAGE_TOKENS", "10")  # 40 characters
    page = {"page_number": 0, "text": "TITLE " + "word " * 20 + "TAIL"}
    llm_segregator([page])
    prompt = fake_llm.calls[0]["prompt"]
    assert "TITLE" in prompt and "TAIL" not in prompt
    excerpt = prompt.split("Page 0:\n")[1].split("\n")[0]
    assert len(excerpt) <= 40 and not excerpt.endswith("wor")  # cut on a word boundary


def test_long_documents_are_classified_in_batches(fake_llm, monkeypatch):
    monkeypatch.setenv("SEGREGATOR_BATCH_PAGES", "5")
    fake_llm.responses["segregator"] = lambda prompt: {
        "itemized_bill": [i for i in range(12) if f"Page {i}:" in prompt]
    }
    result = llm_segregator(_pages(12))
    batches = fake_llm.calls_for("segregator")
    assert len(batches) == 3
    assert "Page 4:" in batches[0]["prompt"] and "Page 5:" not in batches[0]["prompt"]
    assert sorted(result["itemized_bill"]) == list(range(12))
    assert result["other"] == []


def test_one_bad_batch_does_not_lose_the_others(fake_llm, monkeypatch):
    monkeypatch.setenv("SEGREGATOR_BATCH_PAGES", "2")
    fake_llm.responses["segregator"] = lambda prompt: "oops" if "Page 2:" in prompt else {
        "prescription": [i for i in range(4) if f"Page {i}:" in prompt]
    }
    result = llm_segregator(_pages(4))
    assert result["prescription"] == [0, 1]
    assert result["other"] == [2, 3]


def test_api_error_propagates(fake_llm):
    fake_llm.responses["segregator"] = RuntimeError("provider down")
    with pytest.raises(RuntimeError):
        llm_segregator(_pages(1))


def test_prompt_defines_every_category(fake_llm):
    """Undefined categories left insurance e-cards ambiguous next to claim paperwork."""
    llm_segregator(_pages(1))
    prompt = fake_llm.calls[0]["prompt"]
    for category in CATEGORIES:
        assert f"- {category}: " in prompt, category
