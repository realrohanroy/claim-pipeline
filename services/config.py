"""Runtime configuration read from environment variables.

Settings are read on every call so tests (and long-running processes that
change env) always see current values. Nothing here is cached.
"""

import os
from dataclasses import dataclass

DEFAULT_LLM_MODEL = "gpt-4o-mini"


@dataclass(frozen=True)
class Settings:
    llm_model: str
    llm_api_key: str | None
    llm_base_url: str | None
    tesseract_cmd: str | None


def get_settings() -> Settings:
    return Settings(
        llm_model=os.getenv("LLM_MODEL", DEFAULT_LLM_MODEL),
        # LLM_API_KEY lets OpenAI-compatible providers (Groq, Gemini) use their
        # own key; OPENAI_API_KEY is kept as the fallback for backwards compat.
        llm_api_key=os.getenv("LLM_API_KEY") or os.getenv("OPENAI_API_KEY") or None,
        llm_base_url=os.getenv("LLM_BASE_URL") or None,
        tesseract_cmd=os.getenv("TESSERACT_CMD") or None,
    )
