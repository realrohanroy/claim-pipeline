import json

import pytest

from conftest import positional_reply
from services.errors import LLMCallError
from services.llm_segregator import CATEGORIES, llm_segregator


def _pages(n):
    return [{"page_number": i, "text": f"text of page {i}"} for i in range(n)]


def test_returns_every_category(fake_llm):
    fake_llm.responses["segregator"] = {"categories": ["claim_forms", "itemized_bill"]}
    result = llm_segregator(_pages(2))
    assert set(result) == set(CATEGORIES)
    assert result["claim_forms"] == [0]
    assert result["itemized_bill"] == [1]
    assert fake_llm.calls[0]["kwargs"]["response_format"] == {"type": "json_object"}


def test_strips_markdown_fences(fake_llm):
    body = json.dumps({"categories": ["discharge_summary"]})
    fake_llm.responses["segregator"] = "```json\n" + body + "\n```"
    assert llm_segregator(_pages(1))["discharge_summary"] == [0]


def test_pages_are_matched_by_position_not_by_number(fake_llm):
    """Document page numbers never reach the model, so it cannot get them wrong."""
    pages = [{"page_number": 7, "text": "a"}, {"page_number": 8, "text": "b"}]
    fake_llm.responses["segregator"] = {"categories": ["prescription", "cash_receipt"]}
    result = llm_segregator(pages)
    assert result["prescription"] == [7] and result["cash_receipt"] == [8]
    prompt = fake_llm.calls[0]["prompt"]
    assert "--- Page 1 of 2 ---" in prompt and "--- Page 2 of 2 ---" in prompt
    assert "numbered 1 to 2" in prompt


def test_unknown_category_sends_that_page_to_other(fake_llm):
    fake_llm.responses["segregator"] = {"categories": ["claim_forms", "made_up"]}
    result = llm_segregator(_pages(2))
    assert result["claim_forms"] == [0]
    assert result["other"] == [1]


@pytest.mark.parametrize("reply", [
    "not json at all",
    {"categories": ["claim_forms"]},                  # too few
    {"categories": ["other", "other", "other"]},      # too many
    {"claim_forms": [0], "other": [1]},               # old format
    '["claim_forms", "other"]',                       # JSON, but not an object
], ids=["invalid_json", "too_few", "too_many", "old_format", "bare_list"])
def test_unusable_reply_sends_batch_pages_to_other(fake_llm, reply):
    fake_llm.responses["segregator"] = reply
    result = llm_segregator(_pages(2))
    assert result["other"] == [0, 1]  # no page disappears
    assert sum(len(v) for v in result.values()) == 2


def test_each_page_gets_a_token_budget(fake_llm, monkeypatch):
    monkeypatch.setenv("SEGREGATOR_PAGE_TOKENS", "10")  # 40 characters
    page = {"page_number": 0, "text": "TITLE " + "word " * 20 + "TAIL"}
    llm_segregator([page])
    prompt = fake_llm.calls[0]["prompt"]
    assert "TITLE" in prompt and "TAIL" not in prompt
    excerpt = prompt.split("--- Page 1 of 1 ---\n")[1].split("\n")[0]
    assert len(excerpt) <= 40 and not excerpt.endswith("wor")  # cut on a word boundary


def test_long_documents_are_classified_in_batches(fake_llm, monkeypatch):
    monkeypatch.setenv("SEGREGATOR_BATCH_PAGES", "5")
    types = ["itemized_bill"] * 6 + ["discharge_summary"] * 6
    fake_llm.responses["segregator"] = positional_reply(types)
    result = llm_segregator(_pages(12))
    batches = fake_llm.calls_for("segregator")
    assert len(batches) == 3
    assert "text of page 4" in batches[0]["prompt"] and "text of page 5" not in batches[0]["prompt"]
    assert result["itemized_bill"] == list(range(6))
    assert result["discharge_summary"] == list(range(6, 12))
    assert result["other"] == []


def test_one_bad_batch_does_not_lose_the_others(fake_llm, monkeypatch):
    monkeypatch.setenv("SEGREGATOR_BATCH_PAGES", "2")
    fake_llm.responses["segregator"] = lambda prompt: (
        "oops" if "text of page 2" in prompt else {"categories": ["prescription", "prescription"]}
    )
    result = llm_segregator(_pages(4))
    assert result["prescription"] == [0, 1]
    assert result["other"] == [2, 3]


def test_api_error_propagates_as_llm_call_error(fake_llm):
    fake_llm.responses["segregator"] = RuntimeError("provider down")
    with pytest.raises(LLMCallError) as info:
        llm_segregator(_pages(1))
    assert info.value.stage == "segregator" and "provider down" in str(info.value)


def test_unusable_batch_is_recorded_in_errors(fake_llm, monkeypatch):
    monkeypatch.setenv("SEGREGATOR_BATCH_PAGES", "2")
    fake_llm.responses["segregator"] = lambda prompt: (
        {"categories": ["other"]} if "text of page 2" in prompt else {"categories": ["prescription"] * 2}
    )
    errors = []
    result = llm_segregator(_pages(4), errors)
    assert result["other"] == [2, 3]
    assert errors == [{"stage": "segregator", "code": "llm_bad_response",
                       "message": "expected 2 categories, got 1", "pages": [2, 3]}]


def test_prompt_defines_every_category(fake_llm):
    """Undefined categories left insurance e-cards ambiguous next to claim paperwork."""
    llm_segregator(_pages(1))
    prompt = fake_llm.calls[0]["prompt"]
    for category in CATEGORIES:
        assert f"- {category}: " in prompt, category
