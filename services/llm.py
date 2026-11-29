"""Single place that talks to the LLM provider.

Every agent goes through `chat()`, so the client is created lazily (no network
or API key needed at import time) and tests can swap the client by patching
`services.llm.get_llm`.
"""

from functools import lru_cache

from openai import OpenAI

from services.config import get_settings


@lru_cache(maxsize=1)
def get_llm() -> OpenAI:
    settings = get_settings()
    return OpenAI(api_key=settings.llm_api_key, base_url=settings.llm_base_url)


def chat(prompt: str, *, json_mode: bool = False) -> str:
    """Send a single-turn prompt and return the raw text of the reply."""
    kwargs = {"response_format": {"type": "json_object"}} if json_mode else {}
    response = get_llm().chat.completions.create(
        model=get_settings().llm_model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0,
        **kwargs,
    )
    return response.choices[0].message.content
