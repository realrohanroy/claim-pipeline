import importlib

from services import config, llm


def test_defaults(monkeypatch):
    for var in ("LLM_MODEL", "LLM_API_KEY", "OPENAI_API_KEY", "LLM_BASE_URL", "TESSERACT_CMD"):
        monkeypatch.delenv(var, raising=False)
    s = config.get_settings()
    assert s.llm_model == "gpt-4o-mini"
    assert s.llm_api_key is None
    assert s.llm_base_url is None
    assert s.tesseract_cmd is None


def test_env_overrides(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "llama-3.3-70b-versatile")
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setenv("OPENAI_API_KEY", "fallback-key")
    monkeypatch.setenv("LLM_BASE_URL", "https://example.test/v1")
    monkeypatch.setenv("TESSERACT_CMD", "/opt/tesseract")
    s = config.get_settings()
    assert s.llm_model == "llama-3.3-70b-versatile"
    assert s.llm_api_key == "test-key"
    assert s.llm_base_url == "https://example.test/v1"
    assert s.tesseract_cmd == "/opt/tesseract"


def test_openai_key_is_fallback(monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "fallback-key")
    assert config.get_settings().llm_api_key == "fallback-key"


def test_get_llm_builds_client_from_config(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setenv("LLM_BASE_URL", "https://example.test/v1")
    llm.get_llm.cache_clear()
    try:
        client = llm.get_llm()
        assert client.api_key == "test-key"
        assert str(client.base_url).startswith("https://example.test/v1")
        assert llm.get_llm() is client  # created once, then reused
    finally:
        llm.get_llm.cache_clear()


def test_importing_app_needs_no_api_key(monkeypatch):
    import app.routes

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    importlib.reload(app.routes)  # would raise if a client were built at import


def test_chat_uses_configured_model(fake_llm, monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "some-other-model")
    fake_llm.responses["id"] = '{"ok": true}'
    out = llm.chat("Extract patient identity details", json_mode=True)
    assert out == '{"ok": true}'
    call = fake_llm.calls[0]
    assert call["model"] == "some-other-model"
    assert call["kwargs"]["response_format"] == {"type": "json_object"}
    assert call["kwargs"]["temperature"] == 0


def test_chat_without_json_mode(fake_llm):
    llm.chat("medical document classification system")
    assert "response_format" not in fake_llm.calls[0]["kwargs"]
