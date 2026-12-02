"""Тесты LLM-слоя: фабрика провайдера и OpenAI-совместимый клиент."""
from __future__ import annotations

import pytest

from flipper.app.analyzer.factory import make_provider
from flipper.app.analyzer.openai_compat import OpenAICompatProvider
from flipper.config import AnalyzerConfig


def test_factory_local_disabled():
    with pytest.raises(RuntimeError, match="Локальный LLM отключен"):
        make_provider(AnalyzerConfig(provider="local", model="qwen3:8b"))


def test_factory_requires_api_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("FLIPPER_LLM_API_KEY", raising=False)
    cfg = AnalyzerConfig(provider="gemini", model="gemini-2.5-flash", api_key="")
    with pytest.raises(RuntimeError, match="не сконфигурирован"):
        make_provider(cfg)


def test_factory_gemini_uses_openai_compat(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    cfg = AnalyzerConfig(provider="gemini", model="gemini-2.5-flash", api_key_env="GEMINI_API_KEY")
    p = make_provider(cfg)
    assert isinstance(p, OpenAICompatProvider)
    assert p.model == "gemini-2.5-flash"
    assert p.base_url == "https://generativelanguage.googleapis.com/v1beta/openai"


def test_openai_compat_parses_content(monkeypatch):
    from flipper.app.analyzer import openai_compat

    class _Resp:
        status_code = 200
        headers: dict = {}

        def json(self):
            return {"choices": [{"message": {"content": "привет"}}]}

        def raise_for_status(self):
            pass

    class _Client:
        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def post(self, *a, **k):
            return _Resp()

    monkeypatch.setattr(openai_compat.httpx, "Client", _Client)
    p = OpenAICompatProvider("https://api.test/v1", "k", "m")
    assert p.chat("sys", "user") == "привет"


def test_retry_after_parsing():
    from flipper.app.analyzer.openai_compat import _retry_after_seconds

    assert _retry_after_seconds("12") == 12.0
    assert _retry_after_seconds("1m26.4s") == 86.4
    assert _retry_after_seconds("26s") == 26.0
    assert _retry_after_seconds("1m") == 60.0
    assert _retry_after_seconds(None) == 5.0
    assert _retry_after_seconds("garbage") == 5.0
