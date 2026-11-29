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
        "segregator": {"claim_forms": [0], "discharge_summary": [1], "itemized_bill": [2], "identity_document": [3]},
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
    extracted = body["extracted_data"]
    assert extracted["id_data"] == ID_REPLY
    assert extracted["discharge_data"] == DISCHARGE_REPLY
    assert extracted["billing_data"] == BILL_REPLY
    # The OCR text of the scanned page reached the identity agent.
    assert "HOSPITAL ID CARD (ocr)" in replies.calls_for("id")[0]["prompt"]
    assert len(replies.calls_for("segregator")) == 1


def test_missing_claim_id_is_rejected(client, claim_pdf, replies):
    res = client.post("/api/process", files={"file": ("claim.pdf", claim_pdf, "application/pdf")})
    assert res.status_code == 422


@pytest.mark.xfail(reason="Known gap, fixed in Phase 2: the response echoes the full text of every page")
def test_response_does_not_echo_raw_pages(client, claim_pdf, replies):
    assert "pages" not in _post(client, claim_pdf).json()["extracted_data"]
