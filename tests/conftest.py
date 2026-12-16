"""Shared fixtures: a fake LLM client and a fixture-PDF builder.

No test in this suite touches the network. `fake_llm` replaces
`services.llm.get_llm`, so every agent call lands here instead of OpenAI.
"""

import json
import re
import shutil
import threading
import types
from dataclasses import dataclass

import pymupdf as fitz
import pytest

from services import llm

# Substrings that identify which agent sent a prompt. They come from the
# prompts in services/llm_segregator.py and graph/workflow.py.
AGENT_MARKERS = {
    "segregator": "medical document classification system",
    "id": "Extract patient identity details",
    "discharge": "medical document extraction system",
    "bill": "medical billing extraction system",
}


def _agent_for(prompt: str) -> str:
    for agent, marker in AGENT_MARKERS.items():
        if marker in prompt:
            return agent
    raise AssertionError(f"FakeLLM got a prompt it cannot route:\n{prompt[:300]}")


class FakeLLM:
    """Mimics the slice of the OpenAI client the app uses.

    `responses[agent]` may be a string, a dict (sent as JSON), an Exception
    (raised), or a callable taking the prompt and returning one of those.
    """

    def __init__(self):
        self.responses: dict = {}
        self.calls: list[dict] = []
        # Substrings of a reply whose tokens get logprob -3 (p ~= 0.05); all others get 0 (p = 1).
        self.uncertain: set[str] = set()
        self._lock = threading.Lock()  # LangGraph runs parallel nodes in threads
        self.chat = types.SimpleNamespace(completions=types.SimpleNamespace(create=self._create))

    def _create(self, *, model, messages, **kwargs):
        prompt = messages[0]["content"]
        agent = _agent_for(prompt)
        with self._lock:
            self.calls.append({"agent": agent, "model": model, "prompt": prompt, "kwargs": kwargs})

        reply = self.responses.get(agent, "{}")
        if callable(reply):
            reply = reply(prompt)
        if isinstance(reply, Exception):
            raise reply
        if isinstance(reply, dict):
            reply = json.dumps(reply)
        message = types.SimpleNamespace(content=reply)
        logprobs = self._logprobs(reply) if kwargs.get("logprobs") else None
        # Deterministic fake token counts so usage tracking can be asserted.
        usage = types.SimpleNamespace(prompt_tokens=len(prompt) // 4, completion_tokens=len(reply) // 4)
        choice = types.SimpleNamespace(message=message, finish_reason="stop", logprobs=logprobs)
        return types.SimpleNamespace(choices=[choice], usage=usage)

    def _logprobs(self, reply: str):
        low = [m.span() for u in self.uncertain for m in re.finditer(re.escape(u), reply)]
        content, pos = [], 0
        for tok in re.findall(r"\w+|\s+|[^\w\s]", reply):
            end = pos + len(tok)
            lp = -3.0 if any(a < end and pos < b for a, b in low) else 0.0
            content.append(types.SimpleNamespace(token=tok, logprob=lp))
            pos = end
        return types.SimpleNamespace(content=content)

    def calls_for(self, agent: str) -> list[dict]:
        return [c for c in self.calls if c["agent"] == agent]


@pytest.fixture
def fake_llm(monkeypatch):
    fake = FakeLLM()
    monkeypatch.setattr(llm, "get_llm", lambda: fake)
    return fake


@dataclass
class Scanned:
    """A page that holds its text only as an image, so it needs OCR."""

    text: str


def make_pdf(pages: list) -> bytes:
    """Build a PDF in memory. Each item is a str (text layer) or Scanned."""
    doc = fitz.open()
    for item in pages:
        page = doc.new_page()
        if isinstance(item, Scanned):
            scratch = fitz.open()
            scratch_page = scratch.new_page()
            scratch_page.insert_text((72, 100), item.text, fontsize=24)
            pix = scratch_page.get_pixmap(dpi=200)
            page.insert_image(page.rect, pixmap=pix)
            scratch.close()
        else:
            page.insert_text((72, 72), item, fontsize=11)
    data = doc.tobytes()
    doc.close()
    return data


@pytest.fixture
def pdf_builder():
    return make_pdf


def tesseract_available() -> bool:
    from services.config import get_settings

    cmd = get_settings().tesseract_cmd
    return bool(shutil.which(cmd) if cmd else shutil.which("tesseract"))


requires_tesseract = pytest.mark.skipif(
    not tesseract_available(), reason="tesseract binary not installed"
)


def positional_reply(types: list[str]):
    """Fake segregator reply: hands out `types` in page order across batches."""
    import re

    state = {"next": 0}

    def reply(prompt):
        n = int(re.search(r"numbered 1 to (\d+)", prompt).group(1))
        out = types[state["next"]: state["next"] + n]
        state["next"] += n
        return {"categories": out}

    return reply

