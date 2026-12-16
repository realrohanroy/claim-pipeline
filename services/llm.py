"""Single place that talks to the LLM provider.

Every agent goes through `chat()`, so the client is created lazily (no network
or API key needed at import time) and tests can swap the client by patching
`services.llm.get_llm`.

`track_usage()` records tokens and latency for every call made while it is
active. It is process-wide and meant for sequential runs such as the eval
suite; per-request tracing for the API comes with the observability milestone.
"""

import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import lru_cache

from openai import OpenAI

from services.config import get_settings


@dataclass
class CallRecord:
    name: str
    model: str
    prompt_tokens: int | None
    completion_tokens: int | None
    latency_s: float
    error: str | None = None


@dataclass
class UsageLog:
    calls: list[CallRecord] = field(default_factory=list)

    @property
    def prompt_tokens(self) -> int:
        return sum(c.prompt_tokens or 0 for c in self.calls)

    @property
    def completion_tokens(self) -> int:
        return sum(c.completion_tokens or 0 for c in self.calls)


_lock = threading.Lock()
_active: list[UsageLog] = []


@contextmanager
def track_usage():
    log = UsageLog()
    with _lock:
        _active.append(log)
    try:
        yield log
    finally:
        with _lock:
            _active.remove(log)


def _record(rec: CallRecord) -> None:
    with _lock:
        for log in _active:
            log.calls.append(rec)


@lru_cache(maxsize=1)
def get_llm() -> OpenAI:
    settings = get_settings()
    return OpenAI(api_key=settings.llm_api_key, base_url=settings.llm_base_url)


def chat(prompt: str, *, json_mode: bool = False, name: str = "llm") -> str:
    """Send a single-turn prompt and return the raw text of the reply.

    `name` labels the call (e.g. "segregator", "bill_agent") in usage logs.
    """
    settings = get_settings()
    model = settings.llm_model
    kwargs = {"response_format": {"type": "json_object"}} if json_mode else {}
    start = time.perf_counter()
    try:
        response = get_llm().chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0,
            max_tokens=settings.llm_max_tokens,
            **kwargs,
        )
    except Exception as exc:
        _record(CallRecord(name, model, None, None, time.perf_counter() - start, type(exc).__name__))
        raise
    usage = getattr(response, "usage", None)
    _record(CallRecord(
        name,
        model,
        getattr(usage, "prompt_tokens", None),
        getattr(usage, "completion_tokens", None),
        time.perf_counter() - start,
    ))
    return response.choices[0].message.content
