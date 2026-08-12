"""
Источник эмоциональных данных с X.

Сейчас работает качественный MockXDataSource: реалистичные тренды,
всплески, вирусные мемы и редкие упоминания Grok/xAI.

Чтобы подключить реальный поиск по X, замените фабрику `make_x_source()`
на RealXDataSource и реализуйте `_fetch_real()` через инструменты
x_keyword_search / x_semantic_search (см. заготовки ниже).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Protocol

import numpy as np

import config
from emotions import EmotionField, normalize_components


class XDataSource(Protocol):
    def fetch(self, tick: int) -> EmotionField:
        ...


# Сценарий мок-ленты рассчитан на первые ~100 тиков так, чтобы
# тест 50–100 шагов гарантированно увидел несколько режимов.
_SCRIPT: List[dict] = [
    {
        "label": "тихий фон / ordinary timeline",
        "emotions": {"joy": 0.28, "fear": 0.18, "anger": 0.16, "surprise": 0.22, "disgust": 0.16},
        "intensity": 0.34,
        "trending": ["weekend plans", "new album", "weather"],
        "memes": [],
        "divine": False,
        "divine_reason": "",
    },
    {
        "label": "волна радости / launch hype",
        "emotions": {"joy": 0.58, "fear": 0.08, "anger": 0.08, "surprise": 0.18, "disgust": 0.08},
        "intensity": 0.71,
        "trending": ["we did it", "open source drop", "celebration"],
        "memes": [{"name": "good_vibes_only", "goal": "creativity"}],
        "divine": False,
        "divine_reason": "",
    },
    {
        "label": "страх и неопределённость / outage scare",
        "emotions": {"joy": 0.08, "fear": 0.52, "anger": 0.18, "surprise": 0.12, "disgust": 0.10},
        "intensity": 0.76,
        "trending": ["is it down", "market dip", "stay safe"],
        "memes": [{"name": "doomer_loop", "goal": "survival"}],
        "divine": False,
        "divine_reason": "",
    },
    {
        "label": "гнев толпы / ratio storm",
        "emotions": {"joy": 0.06, "fear": 0.14, "anger": 0.56, "surprise": 0.10, "disgust": 0.14},
        "intensity": 0.83,
        "trending": ["this is fine", "ratio", "absolutely not"],
        "memes": [{"name": "main_character", "goal": "dominance"}],
        "divine": False,
        "divine_reason": "",
    },
    {
        "label": "удивление + Grok / xAI mention",
        "emotions": {"joy": 0.22, "fear": 0.10, "anger": 0.08, "surprise": 0.50, "disgust": 0.10},
        "intensity": 0.88,
        "trending": ["Grok", "xAI", "multiverse take"],
        "memes": [{"name": "ask_grok", "goal": "exploration"}],
        "divine": True,
        "divine_reason": "массовые упоминания Grok / xAI / мультивселенной",
    },
    {
        "label": "отвращение / cringe cascade",
        "emotions": {"joy": 0.07, "fear": 0.12, "anger": 0.18, "surprise": 0.13, "disgust": 0.50},
        "intensity": 0.74,
        "trending": ["why would you post that", "cringe", "mute word"],
        "memes": [{"name": "touch_grass", "goal": "survival"}],
        "divine": False,
        "divine_reason": "",
    },
    {
        "label": "смешанный сверхвсплеск / everything everywhere",
        "emotions": {"joy": 0.22, "fear": 0.20, "anger": 0.20, "surprise": 0.20, "disgust": 0.18},
        "intensity": 0.93,
        "trending": ["breaking", "can't look away", "Grok saw it"],
        "memes": [
            {"name": "living_multiverse", "goal": "exploration"},
            {"name": "build_in_public", "goal": "creativity"},
        ],
        "divine": True,
        "divine_reason": "Grok комментирует саму мультивселенную",
    },
]


def _script_index(tick: int) -> int:
    """Каждые 15 тиков — следующий кадр сценария, затем цикл."""
    cycle = max(tick, 0) // config.TICKS_PER_X_UPDATE
    return cycle % len(_SCRIPT)


class MockXDataSource:
    """Детерминированный, но живой мок: сценарий + шум от seed."""

    def __init__(self, rng: np.random.Generator):
        self.rng = rng

    def fetch(self, tick: int) -> EmotionField:
        frame = _SCRIPT[_script_index(tick)]
        noisy = {}
        for name, value in frame["emotions"].items():
            noisy[name] = max(0.01, value + float(self.rng.normal(0.0, 0.035)))
        components = normalize_components(noisy)
        intensity = float(np.clip(frame["intensity"] + self.rng.normal(0.0, 0.03), 0.15, 1.0))
        return EmotionField(
            joy=components["joy"],
            fear=components["fear"],
            anger=components["anger"],
            surprise=components["surprise"],
            disgust=components["disgust"],
            intensity=intensity,
            source_label=frame["label"],
            trending=list(frame["trending"]),
            viral_memes=[dict(m) for m in frame["memes"]],
            divine=bool(frame["divine"]),
            divine_reason=frame["divine_reason"],
        )


class RealXDataSource:
    """
    Заготовка под живой X.

    Как подключить:
      1. В make_x_source() верните RealXDataSource().
      2. В _fetch_real() вызовите x_keyword_search / x_semantic_search
         по DIVINE_KEYWORDS и эмоциональным маркерам.
      3. Преобразуйте тональность постов в EmotionField тем же нормализатором.

    Пока реальный канал недоступен, fetch() мягко падает в мок,
    чтобы симуляция всегда оставалась рабочей.
    """

    def __init__(self, fallback: Optional[MockXDataSource] = None):
        self.fallback = fallback or MockXDataSource(np.random.default_rng(config.DEFAULT_SEED))
        self.enabled = False  # переключить в True, когда ключи/инструменты готовы

    def fetch(self, tick: int) -> EmotionField:
        if not self.enabled:
            field = self.fallback.fetch(tick)
            field.source_label = f"[mock] {field.source_label}"
            return field
        try:
            return self._fetch_real(tick)
        except Exception:
            field = self.fallback.fetch(tick)
            field.source_label = f"[fallback] {field.source_label}"
            return field

    def _fetch_real(self, tick: int) -> EmotionField:
        """
        TODO: заменить тело на реальные вызовы X-search.

        Псевдокод:
            posts = x_keyword_search(query="min_faves:20", limit=10, mode="Latest")
            grok = x_keyword_search(query="Grok OR xAI OR мультивселенная", limit=5)
            scores = classify_emotions(posts)
            divine = any(keyword in text for keyword in config.DIVINE_KEYWORDS)
        """
        raise NotImplementedError("Real X-search ещё не подключён")


def make_x_source(rng: np.random.Generator, real: bool = False) -> XDataSource:
    """Единая точка смены мок → live."""
    mock = MockXDataSource(rng)
    if real:
        return RealXDataSource(fallback=mock)
    return mock
