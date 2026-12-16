"""The claim pipeline as a LangGraph graph.

    segregator ─┬─> id_agent ────────┐
                ├─> discharge_agent ─┼─> aggregator
                └─> bill_agent ──────┘

The segregator classifies every page. Only agents whose document types are
present run, in parallel; with none present the graph goes straight to the
aggregator. Agent failures are recorded in "errors" and the claim continues;
a failed classifier call (LLMCallError) stops the claim.
"""

import logging
import operator
import time
from typing import Annotated, TypedDict

from langgraph.graph import END, StateGraph
from pydantic import ValidationError

from app.schemas import DischargeSummary, IdentityData, ItemizedBill

from services import llm
from services.config import get_settings
from services.confidence import field_confidence
from services.errors import LLMCallError, LLMResponseError, error_record
from services.llm_segregator import llm_segregator
from services.review import build_review
from services.text import fit_to_budget

logger = logging.getLogger(__name__)


class GraphState(TypedDict, total=False):
    claim_id: str
    pages: list
    classification: dict

    id_data: dict | None
    discharge_data: dict | None
    billing_data: dict | None

    # Every node may add to this; LangGraph concatenates the lists.
    errors: Annotated[list, operator.add]
    # Per agent: attempt outcomes and per-field confidence. Merged across parallel agents.
    agent_meta: Annotated[dict, operator.or_]
    result: dict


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


RETRY_SUFFIX = """

Your previous reply was rejected.
Previous reply:
{reply}

Problem: {problem}
Return corrected JSON only."""

# node name -> (prompt, page types it reads, state key, key in the result, output model)
AGENTS = {
    "id_agent": (ID_PROMPT, ["identity_document", "claim_forms", "discharge_summary"], "id_data", "id",
                 IdentityData),
    "discharge_agent": (DISCHARGE_PROMPT, ["discharge_summary"], "discharge_data", "discharge_summary",
                        DischargeSummary),
    "bill_agent": (BILL_PROMPT, ["itemized_bill"], "billing_data", "itemized_bill", ItemizedBill),
}


def _labelled_pages(state: GraphState, doc_types: list[str]) -> str:
    """Pages of the given types, in document order, each headed with its type.

    The label tells an agent what kind of document a value came from, e.g. that
    an "IP no." sits on a discharge summary rather than an insurance card. All
    pages share one token budget (AGENT_INPUT_TOKENS).
    """
    classification = state.get("classification", {})
    type_of = {n: t for t in doc_types for n in classification.get(t, [])}
    pages = [p for p in state.get("pages", []) if p["page_number"] in type_of and p["text"].strip()]
    texts = fit_to_budget([p["text"] for p in pages], get_settings().agent_input_tokens)
    return "\n".join(
        f"--- Page {p['page_number']} ({type_of[p['page_number']]}) ---\n{text}"
        for p, text in zip(pages, texts)
    )


def _log_extra(state: GraphState, node: str, start: float, **fields) -> dict:
    return {"claim_id": state.get("claim_id"), "node": node,
            "duration_ms": round((time.perf_counter() - start) * 1000), **fields}


# --- Nodes ---

def segregator_node(state: GraphState):
    start = time.perf_counter()
    errors: list = []
    classification = llm_segregator(state.get("pages", []), errors)
    counts = {t: len(n) for t, n in classification.items() if n}
    logger.info("pages classified", extra=_log_extra(state, "segregator", start, pages=len(state.get("pages", [])),
                                                     types=counts, errors=len(errors)))
    return {"classification": classification, "errors": errors}


def route_to_agents(state: GraphState) -> list[str]:
    """Agents whose page types are present; the aggregator if there are none."""
    classification = state.get("classification", {})
    nodes = [name for name, (_, types, *_) in AGENTS.items() if any(classification.get(t) for t in types)]
    return nodes or ["aggregator"]


def _describe(exc: ValidationError) -> str:
    """Compact schema errors for the retry prompt and the errors list, without the offending values."""
    return "; ".join(f"{'.'.join(map(str, e['loc'])) or 'reply'}: {e['msg']}" for e in exc.errors()[:10])


def _run_agent(node: str, state: GraphState) -> dict:
    """Extract, validate against the agent's model, and retry with the problem fed back.

    Up to AGENT_MAX_RETRIES extra attempts after a reply that is not JSON or
    fails the schema. A failed provider call is not retried here.
    """
    prompt, doc_types, key, _, model = AGENTS[node]
    settings = get_settings()
    start = time.perf_counter()
    text = _labelled_pages(state, doc_types)
    if not text:  # its pages are all blank
        logger.info("agent skipped", extra=_log_extra(state, node, start, reason="no text"))
        return {key: None}

    base = prompt.format(pages=text)
    current, attempts, problem = base, [], ""
    for _ in range(settings.agent_max_retries + 1):
        reply = None
        try:
            reply = llm.complete(current, json_mode=True, name=node, logprobs=settings.llm_logprobs)
            data = model.model_validate(llm.parse_json_object(reply.text, stage=node)).model_dump()
        except LLMCallError as exc:
            attempts.append("call_error")
            logger.warning("agent failed", extra=_log_extra(state, node, start, error_code=exc.code))
            return {key: None, "errors": [error_record(exc)], "agent_meta": {node: {"attempts": attempts}}}
        except LLMResponseError as exc:
            attempts.append("bad_response")
            # Bad JSON: show it back. Truncated reply: no usable text to show.
            problem, previous = str(exc), reply.text if reply else ""
        except ValidationError as exc:
            attempts.append("schema_error")
            problem, previous = _describe(exc), reply.text
        else:
            attempts.append("valid")
            meta = {"attempts": attempts, "confidence": field_confidence(reply.text, reply.logprobs)}
            logger.info("agent finished", extra=_log_extra(state, node, start, attempts=len(attempts)))
            return {key: data, "agent_meta": {node: meta}}
        current = base + RETRY_SUFFIX.format(reply=(previous or "")[:2000], problem=problem)
        logger.info("agent retry", extra=_log_extra(state, node, start, attempt=len(attempts), reason=attempts[-1]))

    exc = LLMResponseError(f"output still invalid after {len(attempts)} attempts: {problem}", stage=node)
    logger.warning("agent failed", extra=_log_extra(state, node, start, error_code=exc.code))
    return {key: None, "errors": [error_record(exc)], "agent_meta": {node: {"attempts": attempts}}}


def id_agent_node(state: GraphState):
    return _run_agent("id_agent", state)


def discharge_agent_node(state: GraphState):
    return _run_agent("discharge_agent", state)


def bill_agent_node(state: GraphState):
    return _run_agent("bill_agent", state)


def aggregator_node(state: GraphState):
    """The API response: extracted data, review flags and errors; never the page text."""
    classification = state.get("classification", {})
    text_of = {p["page_number"]: p["text"] for p in state.get("pages", [])}
    meta = state.get("agent_meta", {})
    extracted, sources, confidence, failed = {}, {}, {}, []
    for node, (_, doc_types, key, out, _) in AGENTS.items():
        extracted[out] = state.get(key)
        numbers = sorted({n for t in doc_types for n in classification.get(t, [])})
        sources[out] = "\n".join(text_of.get(n, "") for n in numbers)
        confidence[out] = meta.get(node, {}).get("confidence", {})
        attempts = meta.get(node, {}).get("attempts", [])
        if attempts and "valid" not in attempts:
            failed.append(out)
    review = build_review(extracted, sources, confidence, failed, get_settings().review_confidence_threshold)
    return {"result": {
        "claim_id": state.get("claim_id"),
        "classification": classification,
        "extracted": extracted,
        "review": review,
        "errors": state.get("errors", []),
    }}


# --- Build Graph ---

def build_graph():
    builder = StateGraph(GraphState)
    builder.add_node("segregator", segregator_node)
    builder.add_node("id_agent", id_agent_node)
    builder.add_node("discharge_agent", discharge_agent_node)
    builder.add_node("bill_agent", bill_agent_node)
    builder.add_node("aggregator", aggregator_node)

    builder.set_entry_point("segregator")
    builder.add_conditional_edges("segregator", route_to_agents, [*AGENTS, "aggregator"])
    for node in AGENTS:
        builder.add_edge(node, "aggregator")
    builder.add_edge("aggregator", END)
    return builder.compile()
