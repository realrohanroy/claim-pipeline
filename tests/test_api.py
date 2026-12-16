import pytest
from fastapi.testclient import TestClient

from app.main import app
from conftest import Scanned
from services import pdf_loader
from test_nodes import BILL_REPLY, DISCHARGE_REPLY, ID_REPLY


@pytest.fixture
def client():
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


def test_unreadable_pdf_is_a_400(client, replies):
    res = _post(client, b"this is not a pdf")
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
