"""Single place that talks to the LLM provider.

Every agent goes through `chat()`, so the client is created lazily (no network
or API key needed at import time) and tests can swap the client by patching
`services.llm.get_llm`.

`track_usage()` records tokens and latency for every call made while it is
active. It is process-wide and meant for sequential runs such as the eval
suite; per-request tracing for the API comes with the observability milestone.
"""

import json
import logging
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import lru_cache

from openai import OpenAI

from services.config import get_settings
from services.tracing import wrap_client
from services.errors import LLMCallError, LLMResponseError

logger = logging.getLogger(__name__)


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
    return wrap_client(OpenAI(api_key=settings.llm_api_key, base_url=settings.llm_base_url))


@dataclass
class Completion:
    text: str
    # (token, logprob) for each reply token, when logprobs were requested and the provider returned them.
    logprobs: list[tuple[str, float]] | None = None


def complete(prompt: str, *, json_mode: bool = False, name: str = "llm", logprobs: bool = False) -> Completion:
    """Send a single-turn prompt; return the reply text and, if asked for, token logprobs.

    `name` labels the call (e.g. "segregator", "bill_agent") in usage logs.
    Raises LLMCallError if the provider call fails and LLMResponseError if the
    reply was cut off at the token limit.
    """
    settings = get_settings()
    model = settings.llm_model
    kwargs = {"response_format": {"type": "json_object"}} if json_mode else {}
    if logprobs:
        kwargs["logprobs"] = True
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
        latency = time.perf_counter() - start
        _record(CallRecord(name, model, None, None, latency, type(exc).__name__))
        logger.warning("llm call failed", extra={"call": name, "model": model, "error_type": type(exc).__name__,
                                                 "latency_ms": round(latency * 1000)})
        raise LLMCallError(f"{type(exc).__name__}: {exc}", stage=name) from exc
    latency = time.perf_counter() - start
    usage = getattr(response, "usage", None)
    choice = response.choices[0]
    truncated = getattr(choice, "finish_reason", None) == "length"
    rec = CallRecord(name, model, getattr(usage, "prompt_tokens", None), getattr(usage, "completion_tokens", None),
                     latency, "truncated" if truncated else None)
    _record(rec)
    logger.info("llm call", extra={"call": name, "model": model, "prompt_tokens": rec.prompt_tokens,
                                   "completion_tokens": rec.completion_tokens, "latency_ms": round(latency * 1000),
                                   "truncated": truncated})
    if truncated:
        raise LLMResponseError(f"reply cut off at max_tokens={settings.llm_max_tokens}", stage=name)
    tokens = getattr(getattr(choice, "logprobs", None), "content", None)
    return Completion(
        text=choice.message.content,
        logprobs=[(t.token, t.logprob) for t in tokens] if tokens else None,
    )


def chat(prompt: str, *, json_mode: bool = False, name: str = "llm") -> str:
    """complete() without logprobs, returning just the reply text."""
    return complete(prompt, json_mode=json_mode, name=name).text


def parse_json_object(content: str, *, stage: str) -> dict:
    """Parse a reply that must be one JSON object; strips a ``` fence if present."""
    text = (content or "").strip()
    if text.startswith("```"):
        text = text.split("```")[1]
        if text.startswith("json"):
            text = text[4:]
        text = text.strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise LLMResponseError(f"reply is not valid JSON ({exc.msg})", stage=stage) from exc
    if not isinstance(data, dict):
        raise LLMResponseError(f"reply is JSON {type(data).__name__}, expected an object", stage=stage)
    return data


def chat_json(prompt: str, *, name: str) -> dict:
    """chat() in JSON mode, parsed. Raises LLMCallError or LLMResponseError."""
    return parse_json_object(chat(prompt, json_mode=True, name=name), stage=name)
