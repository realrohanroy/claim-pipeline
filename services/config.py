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
    segregator_batch_pages: int = 8
    segregator_page_tokens: int = 400
    ocr_dpi: int = 300
    llm_max_tokens: int = 2048
    agent_input_tokens: int = 3000


def get_settings() -> Settings:
    return Settings(
        llm_model=os.getenv("LLM_MODEL", DEFAULT_LLM_MODEL),
        # LLM_API_KEY lets OpenAI-compatible providers (Groq, Gemini) use their
        # own key; OPENAI_API_KEY is kept as the fallback for backwards compat.
        llm_api_key=os.getenv("LLM_API_KEY") or os.getenv("OPENAI_API_KEY") or None,
        llm_base_url=os.getenv("LLM_BASE_URL") or None,
        tesseract_cmd=os.getenv("TESSERACT_CMD") or None,
        # Pages per classification call, and how much of each page the classifier sees.
        segregator_batch_pages=int(os.getenv("SEGREGATOR_BATCH_PAGES", "8")),
        segregator_page_tokens=int(os.getenv("SEGREGATOR_PAGE_TOKENS", "400")),
        # Render resolution for pages that need OCR but are not a single scan image.
        ocr_dpi=int(os.getenv("OCR_DPI", "300")),
        # Cap on reply length. JSON mode can loop on whitespace until the provider
        # limit (16k tokens, ~4 minutes); a cap makes that fail fast instead.
        llm_max_tokens=int(os.getenv("LLM_MAX_TOKENS", "2048")),
        # Page text each extraction agent sees, shared across its pages.
        agent_input_tokens=int(os.getenv("AGENT_INPUT_TOKENS", "3000")),
    )
