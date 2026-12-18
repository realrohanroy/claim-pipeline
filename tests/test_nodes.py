import pytest

from graph.workflow import (
    aggregator_node,
    route_to_agents,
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
    out = node(STATE)
    assert out[key] == reply
    [meta] = out["agent_meta"].values()
    assert meta["attempts"] == ["valid"]
    call = fake_llm.calls_for(agent)[0]
    assert call["kwargs"]["response_format"] == {"type": "json_object"}
    for text in included:
        assert text in call["prompt"]
    for text in excluded:
        assert text not in call["prompt"]


@node_cases
def test_node_skips_llm_without_relevant_pages(fake_llm, node, agent, key, reply, included, excluded):
    state = {"pages": PAGES, "classification": {"other": [0, 1, 2, 3, 4]}}
    assert node(state) == {key: None}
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
    assert node({"pages": blank, "classification": CLASSIFICATION}) == {key: None}
    assert fake_llm.calls == []


@node_cases
def test_node_input_is_capped_by_token_budget(fake_llm, monkeypatch, node, agent, key, reply, included, excluded):
    monkeypatch.setenv("AGENT_INPUT_TOKENS", "200")  # 800 characters shared by the agent's pages
    long_pages = [dict(p, text=p["text"] + " " + "word " * 400 + "TAIL") for p in PAGES]
    node({"pages": long_pages, "classification": CLASSIFICATION})
    prompt = fake_llm.calls_for(agent)[0]["prompt"]
    assert "TAIL" not in prompt
    for text in included:  # every page keeps its start
        assert text in prompt


@pytest.mark.parametrize("failure,code", [(RuntimeError("provider down"), "llm_call_failed"),
                                          ("not json", "llm_bad_response")], ids=["api_error", "bad_json"])
@node_cases
def test_node_failure_is_recorded(fake_llm, failure, code, node, agent, key, reply, included, excluded):
    fake_llm.responses[agent] = failure
    out = node(STATE)
    assert out[key] is None
    [err] = out["errors"]
    assert err["code"] == code and err["stage"].endswith("_agent")
    assert "Jane" not in str(err)  # no document text in error records


@pytest.mark.parametrize("classification,expected", [
    (CLASSIFICATION, ["id_agent", "discharge_agent", "bill_agent"]),
    ({"itemized_bill": [3]}, ["bill_agent"]),
    ({"claim_forms": [0]}, ["id_agent"]),
    ({"other": [0, 1]}, ["aggregator"]),
    ({}, ["aggregator"]),
])
def test_route_runs_only_agents_with_pages(classification, expected):
    assert route_to_agents({"classification": classification}) == expected


def test_aggregator_builds_result_without_page_text():
    errors = [{"stage": "ocr", "code": "ocr_failed", "message": "x"}]
    state = dict(STATE, id_data=ID_REPLY, discharge_data=DISCHARGE_REPLY, billing_data=BILL_REPLY, errors=errors)
    result = aggregator_node(state)["result"]
    assert set(result) == {"claim_id", "classification", "extracted", "review", "errors"}
    assert result["claim_id"] == "c1" and result["classification"] == CLASSIFICATION
    assert result["extracted"] == {"id": ID_REPLY, "discharge_summary": DISCHARGE_REPLY, "itemized_bill": BILL_REPLY}
    assert result["errors"] == errors
    assert set(result["review"]) == {"needs_review", "checks", "confidence"}
    assert "UNRELATED NOISE" not in str(result)


def test_aggregator_handles_missing_agents():
    assert aggregator_node({})["result"]["extracted"] == {"id": None, "discharge_summary": None, "itemized_bill": None}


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


# --- Phase 3: validation, retries, confidence ---

def test_schema_error_is_fed_back_and_retried(fake_llm):
    bad = {"items": [{"name": "room", "amount": "Rs. 100"}], "total_amount": 100}
    replies = iter([bad, BILL_REPLY])
    fake_llm.responses["bill"] = lambda prompt: next(replies)
    out = bill_agent_node(STATE)
    assert out["billing_data"] == BILL_REPLY
    assert out["agent_meta"]["bill_agent"]["attempts"] == ["schema_error", "valid"]
    retry = fake_llm.calls_for("bill")[1]["prompt"]
    assert "Previous reply:" in retry and "Rs. 100" in retry
    assert "items.0.amount: Input should be a valid number" in retry


def test_extra_keys_fail_the_schema(fake_llm):
    replies = iter([dict(ID_REPLY, gender="F"), ID_REPLY])
    fake_llm.responses["id"] = lambda prompt: next(replies)
    out = id_agent_node(STATE)
    assert out["agent_meta"]["id_agent"]["attempts"] == ["schema_error", "valid"]
    assert "gender: Extra inputs are not permitted" in fake_llm.calls_for("id")[1]["prompt"]


def test_gives_up_after_two_retries(fake_llm):
    fake_llm.responses["discharge"] = "not json"
    out = discharge_agent_node(STATE)
    assert out["discharge_data"] is None
    assert out["agent_meta"]["discharge_agent"]["attempts"] == ["bad_response"] * 3
    assert len(fake_llm.calls_for("discharge")) == 3
    [err] = out["errors"]
    assert err["code"] == "llm_bad_response" and "after 3 attempts" in err["message"]


def test_retry_count_is_configurable(fake_llm, monkeypatch):
    monkeypatch.setenv("AGENT_MAX_RETRIES", "0")
    fake_llm.responses["discharge"] = "not json"
    discharge_agent_node(STATE)
    assert len(fake_llm.calls_for("discharge")) == 1


def test_provider_failure_is_not_retried(fake_llm):
    fake_llm.responses["bill"] = RuntimeError("provider down")
    out = bill_agent_node(STATE)
    assert len(fake_llm.calls_for("bill")) == 1
    assert out["agent_meta"]["bill_agent"]["attempts"] == ["call_error"]


def test_schema_error_messages_do_not_carry_values(fake_llm):
    fake_llm.responses["bill"] = {"items": [], "total_amount": "SECRET-VALUE"}
    out = bill_agent_node(STATE)
    assert "SECRET-VALUE" not in str(out["errors"])


def test_confidence_comes_from_logprobs(fake_llm):
    fake_llm.responses["id"] = ID_REPLY
    fake_llm.uncertain = {"TEST-0001"}
    conf = id_agent_node(STATE)["agent_meta"]["id_agent"]["confidence"]
    assert conf["patient_name"] == 1.0
    assert conf["policy_number"] < 0.5
    assert fake_llm.calls_for("id")[0]["kwargs"]["logprobs"] is True


def test_no_logprobs_means_no_confidence(fake_llm, monkeypatch):
    monkeypatch.setenv("LLM_LOGPROBS", "false")
    fake_llm.responses["id"] = ID_REPLY
    out = id_agent_node(STATE)
    assert out["agent_meta"]["id_agent"]["confidence"] == {}
    assert "logprobs" not in fake_llm.calls_for("id")[0]["kwargs"]
