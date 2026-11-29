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


def test_invalid_json_returns_empty_classification(fake_llm):
    fake_llm.responses["segregator"] = "not json at all"
    result = llm_segregator(_pages(2))
    # Current behaviour: every list is empty, so the pages vanish from the output.
    assert all(v == [] for v in result.values())


def test_prompt_truncates_each_page_to_800_chars(fake_llm):
    page = {"page_number": 0, "text": "A" * 800 + "B" * 50}
    llm_segregator([page])
    prompt = fake_llm.calls[0]["prompt"]
    assert "A" * 800 in prompt
    assert "B" not in prompt


def test_only_first_10_pages_reach_the_model(fake_llm):
    """Documents the current limit: pages 10+ are never shown to the model."""
    fake_llm.responses["segregator"] = {"itemized_bill": list(range(10))}
    result = llm_segregator(_pages(12))
    prompt = fake_llm.calls[0]["prompt"]
    assert "Page 9:" in prompt
    assert "Page 10:" not in prompt
    assert sorted(result["other"]) == [10, 11]


@pytest.mark.xfail(reason="Known gap, fixed in Phase 2: pages after the 10th are never classified")
def test_long_documents_are_fully_classified(fake_llm):
    fake_llm.responses["segregator"] = lambda prompt: {
        "itemized_bill": [i for i in range(12) if f"Page {i}:" in prompt]
    }
    result = llm_segregator(_pages(12))
    assert sorted(result["itemized_bill"]) == list(range(12))


def test_api_error_propagates(fake_llm):
    fake_llm.responses["segregator"] = RuntimeError("provider down")
    with pytest.raises(RuntimeError):
        llm_segregator(_pages(1))
