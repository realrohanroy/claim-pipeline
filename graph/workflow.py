from langgraph.graph import StateGraph
from typing import TypedDict
import json

from services import llm


# ✅ State Schema
class GraphState(TypedDict, total=False):
    claim_id: str
    pages: list
    classification: dict

    id_data: dict
    discharge_data: dict
    billing_data: dict


# --- Nodes ---

def segregator_node(state: GraphState):
    return state


# Per-page character cap for agent input (unchanged here; Phase 2 replaces it with a token budget).
AGENT_PAGE_CHARS = 1500


def _labelled_pages(state: GraphState, doc_types: list[str]) -> str:
    """Pages of the given types, in document order, each headed with its type.

    The label tells an agent what kind of document a number came from, e.g. that
    an "IP no." sits on a discharge summary rather than an insurance card.
    """
    classification = state.get("classification", {})
    type_of = {n: t for t in doc_types for n in classification.get(t, [])}
    return "\n".join(
        f"--- Page {page['page_number']} ({type_of[page['page_number']]}) ---\n"
        f"{page['text'][:AGENT_PAGE_CHARS]}"
        for page in state.get("pages", [])
        if page["page_number"] in type_of and page["text"].strip()
    )


ID_PROMPT = """Extract patient identity details from the claim pages below.
Each page is headed with its document type.

Fields:
- patient_name: the patient's full name as printed
- date_of_birth: as printed
- policy_number: the health insurance policy or member number. Hospital
  numbers (IP no., UHID, MRN, registration, bill or receipt numbers) are NOT
  policy numbers.

Rules:
- Use null for any field that is not printed on these pages. Never guess.
- If pages disagree, prefer the insurance card, then the claim form.
- Return ONLY JSON with exactly the keys patient_name, date_of_birth, policy_number.

{pages}
"""

DISCHARGE_PROMPT = """You are a medical document extraction system.
Extract details of the hospital admission from the discharge summary pages below.

Fields:
- diagnosis: the final or primary diagnosis, as printed
- admission_date: date of admission, as printed
- discharge_date: date of discharge, as printed
- physician_name: the treating or discharging doctor, as printed

Rules:
- Use null for any field that is not printed on these pages. Never guess.
- Return ONLY JSON with exactly the keys diagnosis, admission_date, discharge_date, physician_name.

{pages}
"""

BILL_PROMPT = """You are a medical billing extraction system.
Extract the charges from the hospital bill pages below.

Fields:
- items: every charge line, as a list of objects with name, qty, rate, amount
  (null for a value the line does not print)
- total_amount: the total printed on the bill

Rules:
- Write every number as a plain JSON number: 1650.00, not "1,650.00" or "Rs. 1,650.00".
- Take numbers from the bill. Do not compute a total that is not printed: use null.
- If these pages are not a bill for a patient's stay (for example a tariff
  card or price list), return {{"items": [], "total_amount": null}}.
- Return ONLY JSON with exactly the keys items and total_amount.

{pages}
"""


def _run_agent(prompt: str, doc_types: list[str], state: GraphState, name: str, key: str):
    text = _labelled_pages(state, doc_types)
    if not text:
        return {key: {}}
    try:
        content = llm.chat(prompt.format(pages=text), json_mode=True, name=name)
        return {key: json.loads(content)}
    except:
        return {key: {}}


def id_agent_node(state: GraphState):
    return _run_agent(ID_PROMPT, ["identity_document", "claim_forms", "discharge_summary"],
                      state, "id_agent", "id_data")


def discharge_agent_node(state: GraphState):
    return _run_agent(DISCHARGE_PROMPT, ["discharge_summary"], state, "discharge_agent", "discharge_data")


def bill_agent_node(state: GraphState):
    return _run_agent(BILL_PROMPT, ["itemized_bill"], state, "bill_agent", "billing_data")


def aggregator_node(state: GraphState):
    return {
        "id": state.get("id_data"),
        "discharge_summary": state.get("discharge_data"),
        "itemized_bill": state.get("billing_data"),
    }


# --- Build Graph ---

def build_graph():
    builder = StateGraph(GraphState)

    builder.add_node("segregator", segregator_node)
    builder.add_node("id_agent", id_agent_node)
    builder.add_node("discharge_agent", discharge_agent_node)
    builder.add_node("bill_agent", bill_agent_node)
    builder.add_node("aggregator", aggregator_node)

    builder.set_entry_point("segregator")

    # Parallel execution
    builder.add_edge("segregator", "id_agent")
    builder.add_edge("segregator", "discharge_agent")
    builder.add_edge("segregator", "bill_agent")

    # Merge into aggregator
    builder.add_edge("id_agent", "aggregator")
    builder.add_edge("discharge_agent", "aggregator")
    builder.add_edge("bill_agent", "aggregator")

    return builder.compile()