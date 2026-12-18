"""Optional LangSmith tracing. Off unless LANGSMITH_TRACING=true and LANGSMITH_API_KEY are set.

langsmith is already installed as a dependency of langgraph, so this adds no
package. When on, LangGraph traces each node and the OpenAI client is wrapped
so every LLM call shows its prompt size, tokens and latency.

Claim documents hold personal and medical data, so by default the trace keeps
only the structure and timings: inputs and outputs are hidden unless
LANGSMITH_HIDE_INPUTS / LANGSMITH_HIDE_OUTPUTS are set to false explicitly
(only for fictional test data).
"""

import os


def tracing_enabled() -> bool:
    flag = os.getenv("LANGSMITH_TRACING") or os.getenv("LANGCHAIN_TRACING_V2") or ""
    return flag.lower() == "true"


def configure_tracing() -> None:
    if tracing_enabled():
        os.environ.setdefault("LANGSMITH_HIDE_INPUTS", "true")
        os.environ.setdefault("LANGSMITH_HIDE_OUTPUTS", "true")


def wrap_client(client):
    """Return the OpenAI client wrapped for tracing when tracing is on, else unchanged."""
    if not tracing_enabled():
        return client
    from langsmith.wrappers import wrap_openai

    return wrap_openai(client)
