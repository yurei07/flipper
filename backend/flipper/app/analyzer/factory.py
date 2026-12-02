"""Фабрика LLM-провайдера: только облачный OpenAI-совместимый API (Gemini и др.).

Локальный Ollama/fallback отключены по настройке проекта: используется один провайдер.
"""
from __future__ import annotations

import logging
import os

from flipper.app.analyzer.base import Provider
from flipper.app.analyzer.openai_compat import OpenAICompatProvider
from flipper.config import AnalyzerConfig

log = logging.getLogger(__name__)

# base_url и env-переменная с ключом для популярных бесплатных провайдеров
_PRESETS: dict[str, tuple[str, str]] = {
    "groq": ("https://api.groq.com/openai/v1", "GROQ_API_KEY"),
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai", "GEMINI_API_KEY"),
    "openai": ("https://api.openai.com/v1", "OPENAI_API_KEY"),
    "openrouter": ("https://openrouter.ai/api/v1", "OPENROUTER_API_KEY"),
    "cerebras": ("https://api.cerebras.ai/v1", "CEREBRAS_API_KEY"),
    "together": ("https://api.together.xyz/v1", "TOGETHER_API_KEY"),
}


def make_provider(cfg: AnalyzerConfig) -> Provider:
    """Собирает провайдера по конфигу. Локальный fallback намеренно не используется."""
    provider = (cfg.provider or "gemini").lower()
    if provider == "local":
        raise RuntimeError(
            "Локальный LLM отключен. Укажи analyzer.provider=gemini и GEMINI_API_KEY."
        )

    preset_url, preset_env = _PRESETS.get(provider, ("", ""))
    base_url = cfg.base_url or preset_url
    api_key = (
        cfg.api_key
        or (os.getenv(cfg.api_key_env) if cfg.api_key_env else "")
        or os.getenv(preset_env)
        or os.getenv("FLIPPER_LLM_API_KEY")
        or ""
    )
    if not base_url or not api_key:
        raise RuntimeError(
            f"LLM provider '{provider}' не сконфигурирован: нужен base_url и API key "
            f"(env {preset_env or cfg.api_key_env or 'FLIPPER_LLM_API_KEY'})."
        )

    log.info("LLM: %s (%s)%s", cfg.model, provider, " +фото" if cfg.vision else "")
    return OpenAICompatProvider(
        base_url=base_url,
        api_key=api_key,
        model=cfg.model,
        temperature=cfg.temperature,
        timeout_sec=cfg.timeout_sec,
        retries=cfg.retries,
        max_tokens=cfg.max_tokens,
        vision=cfg.vision,
    )
