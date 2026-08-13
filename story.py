"""Живой нарратив: короткие реплики, привязанные к постам X и событиям мира."""

from __future__ import annotations

from typing import List, Optional

import config
from emotions import EmotionField


def _snip(text: str, n: int = 72) -> str:
    one = " ".join(str(text).split())
    return one if len(one) <= n else one[: n - 1] + "…"


def _top(field: EmotionField) -> Optional[dict]:
    return field.posts[0] if field.posts else None


def narrate_weather(name: str, field: EmotionField) -> Optional[str]:
    top = _top(field)
    quote = _snip(top["text"]) if top else ""
    who = f"@{top['author']}" if top else "лента X"
    likes = f" ({top['likes']}♥)" if top else ""
    emo = field.dominant()
    if emo == "fear":
        return (
            f"{name} получает удар страха из поста {who}{likes}: «{quote}». "
            f"Пространство сжимается, агенты жмутся к центру."
        )
    if emo == "joy":
        return (
            f"В {name} вспыхивает радость — {who}{likes}: «{quote}». "
            f"Мир расширяется, агенты ускоряются."
        )
    if emo == "anger":
        return (
            f"{name} сотрясает гнев {who}{likes}: «{quote}». "
            f"Хаотические импульсы рвут орбиты."
        )
    if emo == "surprise":
        return (
            f"Удивление в {name}: {who}{likes} пишет «{quote}». "
            f"Вспыхивают частицы, законы на миг зыбки."
        )
    if emo == "disgust":
        return (
            f"{name} морщится от отвращения — {who}: «{quote}». "
            f"Энтропия растёт, тела отталкиваются."
        )
    return None


def narrate_event(kind: str, text: str, bubble: Optional[str]) -> Optional[str]:
    where = bubble or "мультивселенная"
    if kind == "wormhole":
        return f"Между мирами рвётся ткань: {text}"
    if kind == "civilization":
        return f"В {where} складывается цивилизация. {text}"
    if kind == "shatter":
        return f"{where} теряет форму: {text}"
    if kind == "divine":
        return f"Божественный отклик в {where}. {text}"
    if kind == "birth":
        return f"Новая жизнь в {where}: {text}"
    if kind == "collapse":
        return f"Коллапс {where}. {text}"
    if kind == "phenomenon":
        return f"Emergent: {text}"
    return None


class StoryReel:
    """Лента живых реплик для пульта."""

    def __init__(self, limit: int = 24):
        self.lines: List[dict] = []
        self.limit = limit

    def add(self, tick: int, text: str, kind: str = "story") -> None:
        if not text:
            return
        if self.lines and self.lines[0]["text"] == text:
            return
        self.lines.insert(0, {"tick": tick, "text": text, "kind": kind})
        self.lines = self.lines[: self.limit]

    def ingest_pack(self, tick: int, pack) -> None:
        import config as cfg

        for bid, field in pack.items():
            name = cfg.BUBBLE_NAMES[bid] if 0 <= bid < len(cfg.BUBBLE_NAMES) else str(bid)
            line = narrate_weather(name, field)
            if line:
                self.add(tick, line, field.dominant())

    def recent(self, n: int = 10) -> List[dict]:
        return self.lines[:n]
