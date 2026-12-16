import pytest

from graph.workflow import (
    aggregator_node,
    bill_agent_node,
    discharge_agent_node,
    id_agent_node,
)

PAGES = [
    {"page_number": 0, "text": "CLAIM FORM patient Jane Testcase"},
    {"page_number": 1, "text": "ID CARD policy TEST-0001"},
    {"page_number": 2, "text": "DISCHARGE SUMMARY diagnosis test"},
    {"page_number": 3, "text": "ITEMIZED BILL room 100"},
    {"page_number": 4, "text": "UNRELATED NOISE"},
]
CLASSIFICATION = {
    "claim_forms": [0],
    "identity_document": [1],
    "discharge_summary": [2],
    "itemized_bill": [3],
    "other": [4],
}
STATE = {"claim_id": "c1", "pages": PAGES, "classification": CLASSIFICATION}

ID_REPLY = {"patient_name": "Jane Testcase", "date_of_birth": "1990-01-01", "policy_number": "TEST-0001"}
DISCHARGE_REPLY = {
    "diagnosis": "test",
    "admission_date": "2026-01-01",
    "discharge_date": "2026-01-03",
    "physician_name": "Dr Example",
}
BILL_REPLY = {"items": [{"name": "room", "qty": 1, "rate": 100, "amount": 100}], "total_amount": 100}

# node, agent, output key, reply, page texts that must reach the prompt, texts that must not
NODES = [
    (id_agent_node, "id", "id_data", ID_REPLY,
     ["CLAIM FORM", "ID CARD", "DISCHARGE SUMMARY"], ["ITEMIZED BILL", "UNRELATED"]),
    (discharge_agent_node, "discharge", "discharge_data", DISCHARGE_REPLY,
     ["DISCHARGE SUMMARY"], ["CLAIM FORM", "ITEMIZED BILL", "UNRELATED"]),
    (bill_agent_node, "bill", "billing_data", BILL_REPLY,
     ["ITEMIZED BILL"], ["CLAIM FORM", "DISCHARGE SUMMARY", "UNRELATED"]),
]
IDS = ["id_agent", "discharge_agent", "bill_agent"]
node_cases = pytest.mark.parametrize("node,agent,key,reply,included,excluded", NODES, ids=IDS)


@node_cases
def test_node_extracts_from_its_pages_only(fake_llm, node, agent, key, reply, included, excluded):
    fake_llm.responses[agent] = reply
    assert node(STATE) == {key: reply}
    call = fake_llm.calls_for(agent)[0]
    assert call["kwargs"]["response_format"] == {"type": "json_object"}
    for text in included:
        assert text in call["prompt"]
    for text in excluded:
        assert text not in call["prompt"]


@node_cases
def test_node_skips_llm_without_relevant_pages(fake_llm, node, agent, key, reply, included, excluded):
    state = {"pages": PAGES, "classification": {"other": [0, 1, 2, 3, 4]}}
    assert node(state) == {key: {}}
    assert fake_llm.calls == []


@node_cases
def test_node_labels_each_page_with_its_type(fake_llm, node, agent, key, reply, included, excluded):
    node(STATE)
    prompt = fake_llm.calls_for(agent)[0]["prompt"]
    for number, doc_type in ((0, "claim_forms"), (1, "identity_document"),
                             (2, "discharge_summary"), (3, "itemized_bill")):
        if PAGES[number]["text"] in prompt:
            assert f"--- Page {number} ({doc_type}) ---\n{PAGES[number]['text']}" in prompt


@node_cases
def test_node_ignores_blank_pages(fake_llm, node, agent, key, reply, included, excluded):
    blank = [dict(p, text="   ") for p in PAGES]
    assert node({"pages": blank, "classification": CLASSIFICATION}) == {key: {}}
    assert fake_llm.calls == []


@node_cases
def test_node_truncates_each_page_to_1500_chars(fake_llm, node, agent, key, reply, included, excluded):
    long_pages = [dict(p, text=p["text"] + " " + "x" * 1600 + "TAIL") for p in PAGES]
    node({"pages": long_pages, "classification": CLASSIFICATION})
    assert "TAIL" not in fake_llm.calls_for(agent)[0]["prompt"]


@pytest.mark.parametrize("failure", [RuntimeError("provider down"), "not json"], ids=["api_error", "bad_json"])
@node_cases
def test_node_failure_is_silent(fake_llm, failure, node, agent, key, reply, included, excluded):
    """Documents current behaviour: any failure becomes {} and nothing records it."""
    fake_llm.responses[agent] = failure
    assert node(STATE) == {key: {}}


def test_aggregator_maps_agent_outputs():
    state = {"id_data": ID_REPLY, "discharge_data": DISCHARGE_REPLY, "billing_data": BILL_REPLY}
    assert aggregator_node(state) == {
        "id": ID_REPLY,
        "discharge_summary": DISCHARGE_REPLY,
        "itemized_bill": BILL_REPLY,
    }


def test_aggregator_handles_missing_agents():
    assert aggregator_node({}) == {"id": None, "discharge_summary": None, "itemized_bill": None}


def test_id_prompt_rules_out_hospital_numbers_and_allows_null(fake_llm):
    """h011: an IP no. on a discharge summary was returned as the policy number."""
    id_agent_node(STATE)
    prompt = fake_llm.calls_for("id")[0]["prompt"]
    assert "IP no." in prompt and "NOT" in prompt
    assert "null" in prompt and "DO NOT return null" not in prompt


def test_bill_prompt_forbids_computed_totals(fake_llm):
    """g063: a tariff card routed here came back with a total that was never printed."""
    bill_agent_node(STATE)
    prompt = fake_llm.calls_for("bill")[0]["prompt"]
    assert "Do not compute a total" in prompt and "tariff" in prompt


def test_bill_prompt_asks_for_plain_json_numbers(fake_llm):
    """'Copy values as printed' produced "1,650.00" and "Rs. 10,050.00" (g065, g028)."""
    bill_agent_node(STATE)
    prompt = fake_llm.calls_for("bill")[0]["prompt"]
    assert "plain JSON number" in prompt and "as printed" not in prompt
