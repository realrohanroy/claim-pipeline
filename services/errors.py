"""Typed pipeline errors and the record format used in the output's "errors" list.

Fatal errors stop a claim (the PDF cannot be read, the classifier cannot be
reached). Everything else is recorded and the claim continues with what it
has, so one failed agent does not lose the other two.
"""


class PipelineError(Exception):
    """Base class. `stage` names where it happened, e.g. "segregator" or "bill_agent"."""

    code = "pipeline_error"

    def __init__(self, message: str, *, stage: str, code: str | None = None):
        super().__init__(message)
        self.stage = stage
        if code:
            self.code = code  # a more specific code than the class default


class PDFReadError(PipelineError):
    """The upload is not a readable PDF. Fatal."""

    code = "pdf_unreadable"


class OCRError(PipelineError):
    """OCR failed on one page; that page continues with no text."""

    code = "ocr_failed"


class LLMCallError(PipelineError):
    """The provider call itself failed (network, auth, rate limit, server error)."""

    code = "llm_call_failed"


class LLMResponseError(PipelineError):
    """The provider answered, but the reply is unusable (not JSON, wrong shape, cut off)."""

    code = "llm_bad_response"


def error_record(exc: PipelineError, **detail) -> dict:
    """JSON-safe entry for the output's "errors" list. Never includes document text."""
    return {"stage": exc.stage, "code": exc.code, "message": str(exc), **detail}
