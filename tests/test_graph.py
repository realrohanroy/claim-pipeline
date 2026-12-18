import pytest

from graph.workflow import build_graph
from services.errors import LLMCallError
from test_nodes import BILL_REPLY, DISCHARGE_REPLY, ID_REPLY, PAGES

SEGREGATOR_REPLY = {"categories": ["claim_forms", "identity_document", "discharge_summary", "itemized_bill", "other"]}


@pytest.fixture
def replies(fake_llm):
    fake_llm.responses.update({"segregator": SEGREGATOR_REPLY, "id": ID_REPLY,
                               "discharge": DISCHARGE_REPLY, "bill": BILL_REPLY})
    return fake_llm


def _run(**state):
    return build_graph().invoke({"claim_id": "c1", "pages": PAGES, **state})


def test_graph_classifies_then_runs_all_three_agents(replies):
    out = _run()
    assert replies.calls[0]["agent"] == "segregator"
    assert sorted(c["agent"] for c in replies.calls[1:]) == ["bill", "discharge", "id"]
    assert out["classification"]["itemized_bill"] == [3]
    assert out["result"]["extracted"] == {"id": ID_REPLY, "discharge_summary": DISCHARGE_REPLY,
                                          "itemized_bill": BILL_REPLY}
    assert out["result"]["errors"] == []


def test_only_agents_for_present_doc_types_run(replies):
    replies.responses["segregator"] = {"categories": ["other", "other", "other", "itemized_bill", "other"]}
    out = _run()
    assert [c["agent"] for c in replies.calls] == ["segregator", "bill"]
    assert out["result"]["extracted"] == {"id": None, "discharge_summary": None, "itemized_bill": BILL_REPLY}


def test_no_known_doc_types_goes_straight_to_result(replies):
    replies.responses["segregator"] = {"categories": ["other"] * 5}
    out = _run()
    assert [c["agent"] for c in replies.calls] == ["segregator"]
    assert out["result"]["extracted"] == {"id": None, "discharge_summary": None, "itemized_bill": None}


def test_one_failed_agent_keeps_the_others_and_is_reported(replies):
    replies.responses["bill"] = RuntimeError("provider down")
    out = _run()
    assert out["result"]["extracted"]["id"] == ID_REPLY
    assert out["result"]["extracted"]["itemized_bill"] is None
    assert [(e["stage"], e["code"]) for e in out["result"]["errors"]] == [("bill_agent", "llm_call_failed")]


def test_errors_passed_in_are_kept(replies):
    earlier = {"stage": "ocr", "code": "ocr_failed", "message": "OCR failed", "pages": [2]}
    replies.responses["discharge"] = "not json"
    errors = _run(errors=[earlier])["result"]["errors"]
    assert errors[0] == earlier
    assert [e["stage"] for e in errors[1:]] == ["discharge_agent"]


def test_classifier_provider_failure_stops_the_claim(replies):
    replies.responses["segregator"] = RuntimeError("provider down")
    with pytest.raises(LLMCallError):
        _run()
