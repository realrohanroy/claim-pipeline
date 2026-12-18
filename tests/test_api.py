import json
import pytest
from fastapi.testclient import TestClient

from app.main import app
from conftest import Scanned
from services import pdf_loader
from test_nodes import BILL_REPLY, DISCHARGE_REPLY, ID_REPLY


API_KEY = "test-key-0123456789"


@pytest.fixture(autouse=True)
def api_keys(monkeypatch):
    monkeypatch.setenv("API_KEYS", f"older-key,{API_KEY}")
    monkeypatch.delenv("AUTH_DISABLED", raising=False)


@pytest.fixture
def client():
    return TestClient(app, headers={"X-API-Key": API_KEY})


@pytest.fixture
def anon():
    """A client that sends no API key."""
    return TestClient(app)


@pytest.fixture
def claim_pdf(pdf_builder):
    return pdf_builder([
        "CLAIM FORM\nPatient: Jane Testcase\nPolicy: TEST-0001",
        "DISCHARGE SUMMARY\nDiagnosis: test condition",
        "ITEMIZED BILL\nRoom charges 100",
        Scanned("HOSPITAL ID CARD"),
    ])


@pytest.fixture
def replies(fake_llm, monkeypatch):
    # Keep the API test independent of a local tesseract install.
    monkeypatch.setattr(pdf_loader, "extract_text_from_image", lambda b: "HOSPITAL ID CARD (ocr)")
    fake_llm.responses.update({
        "segregator": {"categories": ["claim_forms", "discharge_summary", "itemized_bill", "identity_document"]},
        "id": ID_REPLY,
        "discharge": DISCHARGE_REPLY,
        "bill": BILL_REPLY,
    })
    return fake_llm


def _post(client, pdf, claim_id="CLM-TEST-1"):
    return client.post(
        "/api/process",
        data={"claim_id": claim_id},
        files={"file": ("claim.pdf", pdf, "application/pdf")},
    )


def test_process_claim_end_to_end(client, claim_pdf, replies):
    res = _post(client, claim_pdf)
    assert res.status_code == 200
    body = res.json()
    assert body["claim_id"] == "CLM-TEST-1"
    assert body["classification"]["itemized_bill"] == [2]
    assert body["classification"]["identity_document"] == [3]
    assert body["extracted"] == {"id": ID_REPLY, "discharge_summary": DISCHARGE_REPLY, "itemized_bill": BILL_REPLY}
    assert body["errors"] == []
    # The OCR text of the scanned page reached the identity agent.
    assert "HOSPITAL ID CARD (ocr)" in replies.calls_for("id")[0]["prompt"]
    assert len(replies.calls_for("segregator")) == 1


def test_missing_claim_id_is_rejected(client, claim_pdf, replies):
    res = client.post("/api/process", files={"file": ("claim.pdf", claim_pdf, "application/pdf")})
    assert res.status_code == 422


def test_response_does_not_echo_raw_pages(client, claim_pdf, replies):
    body = _post(client, claim_pdf).json()
    assert set(body) == {"claim_id", "classification", "extracted", "review", "errors"}
    assert "Room charges" not in str(body)


def test_broken_pdf_is_a_400(client, replies):
    res = _post(client, b"%PDF-1.7\n...truncated, no objects or trailer")  # PDF header, broken body
    assert res.status_code == 400
    assert res.json()["detail"]["code"] == "pdf_unreadable"
    assert replies.calls == []


def test_provider_failure_is_a_502(client, claim_pdf, replies):
    replies.responses["segregator"] = RuntimeError("provider down")
    res = _post(client, claim_pdf)
    assert res.status_code == 502
    assert res.json()["detail"] == {"stage": "segregator", "code": "llm_call_failed",
                                    "message": "RuntimeError: provider down"}


def test_ocr_failure_is_reported_and_the_claim_continues(client, claim_pdf, replies, monkeypatch):
    def broken(_):
        raise OSError("tesseract crashed")
    monkeypatch.setattr(pdf_loader, "extract_text_from_image", broken)
    body = _post(client, claim_pdf).json()
    assert body["errors"][0] == {"stage": "ocr", "code": "ocr_failed", "message": "OCR failed (OSError)", "pages": [3]}
    assert body["extracted"]["itemized_bill"] == BILL_REPLY


# ---------------------------------------------------------------- Phase 5: request IDs, uploads, health

def test_response_carries_request_id_and_logs_use_it(client, claim_pdf, replies, capsys):
    from services.logs import configure_logging

    configure_logging()
    resp = client.post("/api/process", data={"claim_id": "CLM-TEST-1"},
                       files={"file": ("claim.pdf", claim_pdf, "application/pdf")},
                       headers={"X-Request-ID": "req-abc_123"})
    assert resp.status_code == 200
    assert resp.headers["X-Request-ID"] == "req-abc_123"
    lines = [json.loads(l) for l in capsys.readouterr().err.splitlines() if l.startswith("{")]
    events = {l["event"]: l for l in lines}
    # Log lines from inside the graph (worker threads) carry the request's ID too.
    for event in ("pages classified", "agent finished", "llm call", "request finished"):
        assert events[event]["request_id"] == "req-abc_123", event
    assert events["request finished"]["status"] == 200


def test_unsafe_request_id_is_replaced(client):
    resp = client.get("/health", headers={"X-Request-ID": "bad id\nwith newline"})
    rid = resp.headers["X-Request-ID"]
    assert rid != "bad id\nwith newline" and len(rid) == 32


@pytest.mark.parametrize("body,status,code", [
    (b"", 400, "empty_file"),
    (b"<html>not a pdf</html>", 415, "not_a_pdf"),
])
def test_bad_uploads_are_refused_before_processing(client, fake_llm, body, status, code):
    resp = client.post("/api/process", data={"claim_id": "CLM-1"}, files={"file": ("x.pdf", body, "application/pdf")})
    assert resp.status_code == status
    assert resp.json()["detail"]["code"] == code
    assert fake_llm.calls == []


def test_oversized_upload_is_refused(client, fake_llm, claim_pdf, monkeypatch):
    monkeypatch.setenv("MAX_UPLOAD_MB", str(len(claim_pdf) / 2 / 1024 / 1024))
    resp = _post(client, claim_pdf)
    assert resp.status_code == 413 and resp.json()["detail"]["code"] == "file_too_large"
    assert fake_llm.calls == []


def test_too_many_pages_is_refused(client, fake_llm, claim_pdf, monkeypatch):
    monkeypatch.setenv("MAX_PAGES", "3")
    resp = _post(client, claim_pdf)
    assert resp.status_code == 413 and resp.json()["detail"]["code"] == "too_many_pages"
    assert fake_llm.calls == []


@pytest.mark.parametrize("claim_id", ["", "has space", "x" * 65, "../etc"])
def test_bad_claim_id_is_refused(client, fake_llm, claim_pdf, claim_id):
    resp = client.post("/api/process", data={"claim_id": claim_id},
                       files={"file": ("claim.pdf", claim_pdf, "application/pdf")})
    assert resp.status_code == 422
    assert fake_llm.calls == []


def test_health_makes_no_calls(client, fake_llm):
    assert client.get("/health").json() == {"status": "ok"}
    assert fake_llm.calls == []


def test_ready_reports_missing_pieces(client, monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("TESSERACT_CMD", "no-such-tesseract-binary")
    monkeypatch.delenv("API_KEYS")
    resp = client.get("/ready")
    assert resp.status_code == 503
    assert resp.json() == {"status": "not_ready",
                           "checks": {"tesseract": False, "llm_api_key": False, "api_keys": False}}


def test_tracing_is_off_by_default_and_hides_content_when_on(monkeypatch):
    import os

    from services import tracing

    monkeypatch.delenv("LANGSMITH_TRACING", raising=False)
    monkeypatch.delenv("LANGCHAIN_TRACING_V2", raising=False)
    client_obj = object()
    assert tracing.wrap_client(client_obj) is client_obj

    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    monkeypatch.delenv("LANGSMITH_HIDE_INPUTS", raising=False)
    monkeypatch.delenv("LANGSMITH_HIDE_OUTPUTS", raising=False)
    tracing.configure_tracing()
    assert os.environ["LANGSMITH_HIDE_INPUTS"] == "true" and os.environ["LANGSMITH_HIDE_OUTPUTS"] == "true"


# ---------------------------------------------------------------- API keys

def _upload(pdf):
    return {"data": {"claim_id": "CLM-1"}, "files": {"file": ("claim.pdf", pdf, "application/pdf")}}


def test_missing_key_is_401_and_nothing_runs(anon, claim_pdf, replies):
    resp = anon.post("/api/process", **_upload(claim_pdf))
    assert resp.status_code == 401
    assert resp.json()["detail"]["code"] == "missing_api_key"
    assert resp.headers["WWW-Authenticate"] == "Bearer"
    assert replies.calls == []


def test_wrong_key_is_401(anon, claim_pdf, replies):
    resp = anon.post("/api/process", headers={"X-API-Key": "nope"}, **_upload(claim_pdf))
    assert resp.status_code == 401 and resp.json()["detail"]["code"] == "invalid_api_key"
    assert replies.calls == []


@pytest.mark.parametrize("headers", [{"X-API-Key": "older-key"}, {"Authorization": f"Bearer {API_KEY}"}])
def test_any_configured_key_works_in_either_header(anon, claim_pdf, replies, headers):
    assert anon.post("/api/process", headers=headers, **_upload(claim_pdf)).status_code == 200


def test_auth_is_checked_before_the_upload(anon, replies):
    resp = anon.post("/api/process", **_upload(b"not a pdf"))
    assert resp.status_code == 401


def test_no_keys_configured_fails_closed(anon, claim_pdf, replies, monkeypatch):
    monkeypatch.delenv("API_KEYS")
    resp = anon.post("/api/process", **_upload(claim_pdf))
    assert resp.status_code == 503 and resp.json()["detail"]["code"] == "auth_not_configured"
    assert replies.calls == []


def test_auth_can_be_disabled_on_purpose(anon, claim_pdf, replies, monkeypatch):
    monkeypatch.delenv("API_KEYS")
    monkeypatch.setenv("AUTH_DISABLED", "true")
    assert anon.post("/api/process", **_upload(claim_pdf)).status_code == 200


def test_health_needs_no_key(anon):
    assert anon.get("/health").status_code == 200


def test_key_never_appears_in_logs(client, claim_pdf, replies, capsys):
    from services.logs import configure_logging

    configure_logging()
    client.post("/api/process", **_upload(claim_pdf))
    err = capsys.readouterr().err
    assert API_KEY not in err
    assert '"key_id"' in err
