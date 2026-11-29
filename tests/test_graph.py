import pytest

from graph.workflow import build_graph
from test_nodes import BILL_REPLY, CLASSIFICATION, DISCHARGE_REPLY, ID_REPLY, STATE


@pytest.fixture
def replies(fake_llm):
    fake_llm.responses.update({"id": ID_REPLY, "discharge": DISCHARGE_REPLY, "bill": BILL_REPLY})
    return fake_llm


def test_graph_runs_all_three_agents(replies):
    result = build_graph().invoke(STATE)
    assert sorted(c["agent"] for c in replies.calls) == ["bill", "discharge", "id"]
    assert result["id_data"] == ID_REPLY
    assert result["discharge_data"] == DISCHARGE_REPLY
    assert result["billing_data"] == BILL_REPLY
    assert result["classification"] == CLASSIFICATION


def test_graph_does_not_classify(replies):
    """The segregator node is a pass-through; classification must be supplied by the caller."""
    build_graph().invoke(STATE)
    assert replies.calls_for("segregator") == []


def test_every_agent_node_runs_regardless_of_doc_types(replies):
    """Documents current behaviour: all three nodes run; absent types just exit early."""
    result = build_graph().invoke(dict(STATE, classification={"itemized_bill": [3]}))
    assert [c["agent"] for c in replies.calls] == ["bill"]
    assert result["id_data"] == {}
    assert result["discharge_data"] == {}


@pytest.mark.xfail(reason="Known gap, fixed in Phase 2: aggregator keys are not in GraphState, so LangGraph drops them")
def test_graph_returns_aggregated_output(replies):
    result = build_graph().invoke(STATE)
    assert result["itemized_bill"] == BILL_REPLY
