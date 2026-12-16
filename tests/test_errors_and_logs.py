import json
import logging
import types

import pytest

from services import llm
from services.errors import LLMCallError, LLMResponseError, PDFReadError, error_record
from services.logs import JSONFormatter
from services.text import excerpt, fit_to_budget


def test_error_record_is_json_safe():
    rec = error_record(PDFReadError("not a PDF", stage="pdf_loader"), detail=1)
    assert rec == {"stage": "pdf_loader", "code": "pdf_unreadable", "message": "not a PDF", "detail": 1}
    json.dumps(rec)


def test_json_formatter_includes_extra_fields():
    record = logging.makeLogRecord({"name": "x", "levelname": "INFO", "msg": "agent finished",
                                    "claim_id": "C1", "duration_ms": 5})
    entry = json.loads(JSONFormatter().format(record))
    assert entry["event"] == "agent finished" and entry["claim_id"] == "C1" and entry["duration_ms"] == 5


def test_truncated_reply_raises_and_is_recorded(fake_llm, monkeypatch):
    original = fake_llm._create

    def cut_off(**kwargs):
        response = original(**kwargs)
        response.choices[0].finish_reason = "length"
        return response

    monkeypatch.setattr(fake_llm.chat, "completions", types.SimpleNamespace(create=cut_off))
    with llm.track_usage() as usage, pytest.raises(LLMResponseError, match="cut off"):
        llm.chat("Extract patient identity details", name="id_agent")
    assert usage.calls[0].error == "truncated"


@pytest.mark.parametrize("reply,match", [("nope", "not valid JSON"), ("[1]", "expected an object")])
def test_chat_json_rejects_non_objects(fake_llm, reply, match):
    fake_llm.responses["id"] = reply
    with pytest.raises(LLMResponseError, match=match):
        llm.chat_json("Extract patient identity details", name="id_agent")


def test_chat_json_strips_fences(fake_llm):
    fake_llm.responses["id"] = '```json\n{"a": 1}\n```'
    assert llm.chat_json("Extract patient identity details", name="id_agent") == {"a": 1}


def test_provider_failure_becomes_llm_call_error(fake_llm):
    fake_llm.responses["id"] = ConnectionError("boom")
    with pytest.raises(LLMCallError) as info:
        llm.chat("Extract patient identity details", name="id_agent")
    assert info.value.stage == "id_agent" and isinstance(info.value.__cause__, ConnectionError)


def test_excerpt_cuts_on_word_boundary():
    assert excerpt("alpha beta gamma", 3) == "alpha beta"  # 12 chars -> "alpha beta g" -> word boundary


def test_fit_to_budget_gives_short_pages_room_to_long_ones():
    short, long = "id card", "word " * 1000
    out = fit_to_budget([short, long], token_budget=300)  # 1200 chars
    assert out[0] == short
    assert 1150 <= len(out[1]) <= 1200 - len(short)
    assert fit_to_budget(["a", "b"], 100) == ["a", "b"]
