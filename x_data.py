"""
Источник эмоциональных данных с X.

Каналы (в порядке приоритета):
  1. Официальный xAI Responses API + встроенный tool `x_search`,
     если задан XAI_API_KEY (env / .env).
  2. Живой кэш постов, снятый инструментами Grok (x_keyword_search /
     x_semantic_search) в этой сессии — snapshots/x_live_cache.json.
  3. MockXDataSource, если оба канала недоступны.

Каждый вызов fetch() заново идёт в выбранный канал (каждые 15 тиков).
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Protocol, Tuple

import numpy as np

import config
from emotions import EmotionField, average_fields, normalize_components

XAI_API_URL = "https://api.x.ai/v1/responses"
XAI_DEFAULT_MODEL = "grok-4.5"
LIVE_CACHE_PATH = Path("snapshots") / "x_live_cache.json"


class XDataSource(Protocol):
    def fetch(self, tick: int) -> EmotionField:
        ...

    def fetch_pack(self, tick: int) -> Dict[int, EmotionField]:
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

    def fetch_pack(self, tick: int) -> Dict[int, EmotionField]:
        """Каждый пузырь читает свой кадр сценария со сдвигом."""
        if not config.LOCAL_X_WEATHER:
            field = self.fetch(tick)
            return {i: EmotionField.from_dict(field.to_dict()) for i in range(config.NUM_BUBBLES)}
        pack: Dict[int, EmotionField] = {}
        cycle = max(tick, 0) // config.TICKS_PER_X_UPDATE
        for bubble_id in range(config.NUM_BUBBLES):
            idx = (cycle + bubble_id) % len(_SCRIPT)
            frame = _SCRIPT[idx]
            noisy = {}
            for name, value in frame["emotions"].items():
                noisy[name] = max(0.01, value + float(self.rng.normal(0.0, 0.04)))
            components = normalize_components(noisy)
            intensity = float(np.clip(frame["intensity"] + self.rng.normal(0.0, 0.03), 0.15, 1.0))
            pack[bubble_id] = EmotionField(
                joy=components["joy"],
                fear=components["fear"],
                anger=components["anger"],
                surprise=components["surprise"],
                disgust=components["disgust"],
                intensity=intensity,
                source_label=f"[mock local {config.BUBBLE_NAMES[bubble_id]}] {frame['label']}",
                trending=list(frame["trending"]),
                viral_memes=[dict(m) for m in frame["memes"]],
                divine=bool(frame["divine"]),
                divine_reason=frame["divine_reason"],
            )
        return pack


# ---------------------------------------------------------------------------
# Лексикон и правила мемов — локальный анализ, не зависит от LLM
# ---------------------------------------------------------------------------
_LEXICON: Dict[str, Tuple[str, ...]] = {
    "joy": (
        "happy", "joy", "love", "amazing", "wonderful", "congrats", "congratulations",
        "we did it", "beautiful", "proud", "celebrate", "won", "win", "lol", "haha",
        "incredible", "best", "so happy", "thank you", "grateful", "радость", "счасть",
        "ура", "любим", "горжусь", "wow!",
    ),
    "fear": (
        "scared", "afraid", "fear", "crash", "dump", "collapse", "warning", "danger",
        "war", "attack", "stay safe", "crisis", "panic", "threat", "breaking",
        "страх", "ужас", "катастроф", "война", "обвал", "кризис",
    ),
    "anger": (
        "hate", "angry", "rage", "outrage", "shame", "scam", "liar", "lies",
        "traitor", "ratio", "furious", "pissed", "fuck", "infuriat", "гнев",
        "ненавиж", "позор", "мошен", "ярость",
    ),
    "surprise": (
        "wow", "whoa", "unbelievable", "shock", "shocked", "unexpected", "wait what",
        "never happen", "plot twist", "удивл", "шок", "неожидан", "невероятн",
    ),
    "disgust": (
        "disgust", "gross", "cringe", "nauseous", "sickening", "repuls", "nasty",
        "vile", "отвращ", "кринж", "мерзк", "тошн",
    ),
}

_MEME_RULES: Tuple[Tuple[Tuple[str, ...], str, str], ...] = (
    (("crash", "dump", "market", "crisis"), "doomer_loop", "survival"),
    (("hate", "ratio", "scam", "liar"), "main_character", "dominance"),
    (("congrats", "we did it", "so happy", "love this"), "good_vibes_only", "creativity"),
    (("grok", "xai", "ask grok"), "ask_grok", "exploration"),
    (("cringe", "disgust", "nauseous"), "touch_grass", "survival"),
    (("multiverse", "мультивселен"), "living_multiverse", "exploration"),
    (("ai", "twitch", "opt out"), "build_in_public", "creativity"),
)


def _load_dotenv() -> None:
    for path in (Path(".env"), Path(__file__).resolve().parent / ".env"):
        if not path.exists():
            continue
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def resolve_xai_api_key() -> Optional[str]:
    _load_dotenv()
    for name in ("XAI_API_KEY", "xai_api_key"):
        value = os.environ.get(name, "").strip()
        if value:
            return value
    key_file = os.environ.get("XAI_API_KEY_FILE", "").strip()
    if key_file and Path(key_file).exists():
        text = Path(key_file).read_text(encoding="utf-8").strip()
        if text:
            return text
    return None


def _log(message: str) -> None:
    print(f"[x_data] {message}", file=sys.stderr, flush=True)


def classify_posts(posts: Iterable[dict], source_label: str) -> EmotionField:
    """
    Жёсткая тональность: каждый пост отдаёт вес своей доминанте.
    Почти без усреднения «всего со всем».
    """
    scores = {name: 0.0 for name in config.EMOTIONS}
    trending: List[str] = []
    memes: List[Dict] = []
    divine = False
    divine_hits: List[str] = []
    seen_meme = set()
    scored: List[dict] = []

    items = list(posts)
    if not items:
        raise ValueError("пустой набор постов — классифицировать нечего")

    loudest = 0.0
    for post in items:
        text = str(post.get("text") or post.get("content") or "")
        low = text.lower()
        likes = float(post.get("likes") or post.get("favorites") or 0)
        reposts = float(post.get("reposts") or post.get("retweets") or 0)
        weight = 1.0 + np.log1p(max(0.0, likes + 2.0 * reposts))
        local = {name: 0.0 for name in config.EMOTIONS}
        for emotion, words in _LEXICON.items():
            local[emotion] = float(sum(low.count(word) for word in words))
        if sum(local.values()) <= 0:
            local["surprise"] = 0.12
        dominant = max(local, key=local.get)
        # Пост целиком идёт в свою доминанту (жёсткая связь).
        scores[dominant] += weight * (1.0 + local[dominant])
        loudest = max(loudest, weight)
        author = str(post.get("author") or post.get("user") or post.get("handle") or "x-user")
        scored.append(
            {
                "text": text,
                "author": author.lstrip("@"),
                "likes": int(likes),
                "reposts": int(reposts),
                "emotion": dominant,
                "weight": float(weight),
                "url": str(post.get("url") or ""),
            }
        )
        for token in re.findall(r"[#@][\w_]+", text):
            if token not in trending:
                trending.append(token)
        for keys, meme_name, goal in _MEME_RULES:
            if meme_name in seen_meme:
                continue
            if any(k in low for k in keys):
                memes.append({"name": meme_name, "goal": goal})
                seen_meme.add(meme_name)
        for keyword in config.DIVINE_KEYWORDS:
            if keyword.lower() in low:
                divine = True
                if keyword not in divine_hits:
                    divine_hits.append(keyword)

    scored.sort(key=lambda p: -p["weight"])
    components = normalize_components(scores)
    peak = max(components.values()) if components else 0.2
    # Пик в квадрате — доминанта ещё резче.
    sharp = {k: v ** 1.65 for k, v in components.items()}
    components = normalize_components(sharp)
    peak = max(components.values())
    intensity = float(np.clip(0.38 + 0.52 * peak + 0.08 * min(1.0, loudest / 8.0), 0.22, 1.0))
    if not trending:
        trending = [max(components, key=components.get)]
    reason = "упоминания " + ", ".join(divine_hits[:4]) if divine else ""
    return EmotionField(
        joy=components["joy"],
        fear=components["fear"],
        anger=components["anger"],
        surprise=components["surprise"],
        disgust=components["disgust"],
        intensity=intensity,
        source_label=source_label,
        trending=trending[:6],
        viral_memes=memes[:3],
        divine=divine,
        divine_reason=reason,
        posts=scored[:8],
    )


def _extract_output_text(payload: dict) -> str:
    if isinstance(payload.get("output_text"), str) and payload["output_text"].strip():
        return payload["output_text"]
    chunks: List[str] = []
    for item in payload.get("output") or []:
        if not isinstance(item, dict):
            continue
        if item.get("type") == "message":
            for part in item.get("content") or []:
                if isinstance(part, dict) and part.get("type") in {"output_text", "text"}:
                    chunks.append(str(part.get("text") or ""))
        if item.get("type") == "output_text" and item.get("text"):
            chunks.append(str(item["text"]))
    return "\n".join(chunks).strip()


def _parse_json_blob(text: str) -> Optional[dict]:
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    match = re.search(r"\{[\s\S]*\}", text)
    if not match:
        return None
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return None


def fetch_via_xai_api(tick: int, api_key: str) -> Tuple[EmotionField, List[dict]]:
    """Живой запрос: Responses API + server-side tool x_search."""
    today = date.today()
    from_date = (today - timedelta(days=2)).isoformat()
    prompt = (
        "Search X (Twitter) RIGHT NOW for:\n"
        "1) latest high-engagement posts with strong emotion "
        "(joy, fear, anger, surprise, disgust) from the last hours;\n"
        "2) breaking / crash / war / outrage posts;\n"
        "3) mentions of Grok, xAI, multiverse, мультивселенная.\n"
        "Use the x_search tool. Then reply with ONLY compact JSON:\n"
        "{"
        '"joy":0-1,"fear":0-1,"anger":0-1,"surprise":0-1,"disgust":0-1,'
        '"intensity":0-1,"trending":["..."],'
        '"viral_memes":[{"name":"slug","goal":"survival|exploration|dominance|creativity"}],'
        '"divine":false,"divine_reason":"",'
        '"posts":[{"text":"...","likes":0,"reposts":0}]'
        "}\n"
        "posts: include 8-16 short texts you actually found. No markdown."
    )
    model = os.environ.get("XAI_MODEL", XAI_DEFAULT_MODEL)
    body = {
        "model": model,
        "input": prompt,
        "tools": [{"type": "x_search", "from_date": from_date}],
    }
    request = urllib.request.Request(
        XAI_API_URL,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": "emotion-driven-multiverse/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:500]
        raise RuntimeError(f"xAI HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"xAI сеть недоступна: {exc.reason}") from exc

    text = _extract_output_text(payload)
    parsed = _parse_json_blob(text) or {}
    posts = list(parsed.get("posts") or [])
    if posts:
        field = classify_posts(posts, f"[x_search api t={tick} {model}]")
        # Если модель явно пометила divine — не спорим.
        if parsed.get("divine"):
            field.divine = True
            field.divine_reason = str(parsed.get("divine_reason") or field.divine_reason)
        if parsed.get("trending"):
            field.trending = list(parsed["trending"])[:6]
        return field, posts

    # Модель вернула только оценки — принимаем их, если они есть.
    raw = {name: float(parsed.get(name, 0.0)) for name in config.EMOTIONS}
    if sum(raw.values()) > 0:
        components = normalize_components(raw)
        return (
            EmotionField(
                joy=components["joy"],
                fear=components["fear"],
                anger=components["anger"],
                surprise=components["surprise"],
                disgust=components["disgust"],
                intensity=float(np.clip(parsed.get("intensity", 0.55), 0.18, 1.0)),
                source_label=f"[x_search api-scores t={tick} {model}]",
                trending=list(parsed.get("trending") or ["x_search"])[:6],
                viral_memes=list(parsed.get("viral_memes") or [])[:3],
                divine=bool(parsed.get("divine")),
                divine_reason=str(parsed.get("divine_reason") or ""),
            ),
            posts,
        )
    raise RuntimeError(f"xAI ответ без постов и без оценок: {text[:240]!r}")


def load_live_cache() -> List[dict]:
    if not LIVE_CACHE_PATH.exists():
        return []
    data = json.loads(LIVE_CACHE_PATH.read_text(encoding="utf-8"))
    return list(data.get("batches") or [])


def fetch_via_live_cache(tick: int) -> Tuple[EmotionField, List[dict], str]:
    batches = load_live_cache()
    if not batches:
        raise RuntimeError(f"нет живого кэша {LIVE_CACHE_PATH}")
    index = max(tick, 0) // config.TICKS_PER_X_UPDATE % len(batches)
    batch = batches[index]
    posts = list(batch.get("posts") or [])
    label = batch.get("label") or f"live-cache[{index}]"
    captured = batch.get("captured_at") or "?"
    field = classify_posts(posts, f"[grok x_keyword_search {label} @ {captured}]")
    return field, posts, f"cache[{index}/{len(batches)}]"


_LENS_HINTS = {
    "joy": ("радость", "we did it", "joy"),
    "anger": ("гнев", "hate", "outrage"),
    "surprise": ("удивлен", "wow", "surprise"),
    "divine": ("grok", "xai", "divine"),
    "mixed": ("сейчас", "mixed", "ordinary"),
    "fear": ("страх", "crash", "fear"),
    "disgust": ("отвращен", "disgust", "cringe"),
}


def _index_batches_by_lens(batches: List[dict]) -> Dict[str, int]:
    keyed: Dict[str, int] = {}
    unused = set(range(len(batches)))
    for lens, hints in _LENS_HINTS.items():
        for i, batch in enumerate(batches):
            if i not in unused:
                continue
            label = str(batch.get("label") or "").lower()
            if any(h in label for h in hints):
                keyed[lens] = i
                unused.discard(i)
                break
    # Если какой-то линзе не нашлось метки — добиваем оставшимися пачками.
    for lens in config.BUBBLE_LENSES:
        if lens in keyed:
            continue
        if unused:
            keyed[lens] = unused.pop()
    return keyed


def _batch_for_bubble(bubble_id: int, tick: int, batches: List[dict]) -> Tuple[dict, int]:
    """Домашняя линза + сдвиг по циклам. Соседи всегда на разных срезах."""
    keyed = _index_batches_by_lens(batches)
    order = list(config.BUBBLE_LENSES)
    cycle = max(tick, 0) // config.TICKS_PER_X_UPDATE
    home = bubble_id % len(order)
    lens = order[(home + cycle) % len(order)]
    index = keyed.get(lens, home % len(batches))
    return batches[index], index


def fetch_via_live_cache_pack(tick: int) -> Dict[int, EmotionField]:
    batches = load_live_cache()
    if not batches:
        raise RuntimeError(f"нет живого кэша {LIVE_CACHE_PATH}")
    pack: Dict[int, EmotionField] = {}
    for bubble_id in range(config.NUM_BUBBLES):
        batch, index = _batch_for_bubble(bubble_id, tick, batches)
        posts = list(batch.get("posts") or [])
        label = batch.get("label") or f"slice-{index}"
        captured = batch.get("captured_at") or "?"
        name = config.BUBBLE_NAMES[bubble_id]
        lens = config.BUBBLE_LENSES[bubble_id]
        pack[bubble_id] = classify_posts(
            posts,
            f"[local {name}/{lens} x_keyword_search {label} @ {captured}]",
        )
    return pack


def fetch_via_xai_api_pack(tick: int, api_key: str) -> Dict[int, EmotionField]:
    """Один вызов x_search: семь разных срезов ленты."""
    today = date.today()
    from_date = (today - timedelta(days=2)).isoformat()
    lenses = list(config.BUBBLE_LENSES)
    names = list(config.BUBBLE_NAMES)
    prompt = (
        "Search X RIGHT NOW for SEVEN DIFFERENT slices of the timeline. "
        "Use x_search. Slices:\n"
        "0 joy/celebration latest high-engagement\n"
        "1 anger/outrage/hate/ratio\n"
        "2 surprise/wow/shock unexpected\n"
        "3 Grok OR xAI OR мультивселенная OR multiverse\n"
        "4 mixed latest high engagement (last hours)\n"
        "5 fear/crash/war/panic/breaking\n"
        "6 disgust/cringe/nauseous/gross\n"
        "Reply with ONLY JSON:\n"
        '{"slices":[{"id":0,"posts":[{"text":"...","likes":0,"reposts":0}]}]}"\n'
        "Each slice needs 5-8 real posts you found. No markdown."
    )
    model = os.environ.get("XAI_MODEL", XAI_DEFAULT_MODEL)
    body = {
        "model": model,
        "input": prompt,
        "tools": [{"type": "x_search", "from_date": from_date}],
    }
    request = urllib.request.Request(
        XAI_API_URL,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": "emotion-driven-multiverse/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:500]
        raise RuntimeError(f"xAI HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"xAI сеть недоступна: {exc.reason}") from exc

    parsed = _parse_json_blob(_extract_output_text(payload)) or {}
    slices = {int(item.get("id", -1)): item for item in parsed.get("slices") or [] if isinstance(item, dict)}
    if len(slices) < 3:
        raise RuntimeError("xAI pack: мало срезов, падаю в кэш")
    pack: Dict[int, EmotionField] = {}
    for bubble_id in range(config.NUM_BUBBLES):
        item = slices.get(bubble_id) or slices.get(bubble_id % max(len(slices), 1))
        posts = list((item or {}).get("posts") or [])
        if not posts:
            raise RuntimeError(f"xAI pack: пустой срез {bubble_id}")
        name = names[bubble_id]
        lens = lenses[bubble_id]
        pack[bubble_id] = classify_posts(posts, f"[local {name}/{lens} x_search api t={tick}]")
    return pack


class RealXDataSource:
    """Живой X. API → кэш Grok-инструментов → мок."""

    def __init__(self, fallback: Optional[MockXDataSource] = None):
        self.fallback = fallback or MockXDataSource(np.random.default_rng(config.DEFAULT_SEED))
        self.enabled = True
        self.history: List[dict] = []
        self.last_error: Optional[str] = None
        self.last_channel: str = "uninitialized"

    def fetch(self, tick: int) -> EmotionField:
        pack = self.fetch_pack(tick)
        return average_fields(list(pack.values()), label=f"ensemble t={tick}")

    def fetch_pack(self, tick: int) -> Dict[int, EmotionField]:
        if not self.enabled:
            return self.fallback.fetch_pack(tick)
        try:
            pack = self._fetch_real_pack(tick)
            self.last_error = None
            self._record_pack(tick, pack)
            return pack
        except Exception as exc:
            self.last_error = f"{type(exc).__name__}: {exc}"
            _log(f"t={tick} реальный pack недоступен → мок. {self.last_error}")
            self.last_channel = "fallback-mock"
            pack = self.fallback.fetch_pack(tick)
            self._record_pack(tick, pack, error=self.last_error)
            return pack

    def _record_pack(self, tick: int, pack: Dict[int, EmotionField], error: Optional[str] = None) -> None:
        snapshot = {
            "tick": tick,
            "channel": self.last_channel,
            "local": bool(config.LOCAL_X_WEATHER),
            "bubbles": {},
        }
        if error:
            snapshot["error"] = error
        for bid, field in pack.items():
            snapshot["bubbles"][str(bid)] = {
                "name": config.BUBBLE_NAMES[bid],
                "lens": config.BUBBLE_LENSES[bid],
                "label": field.source_label,
                "dominant": field.dominant(),
                "intensity": field.intensity,
                "emotions": field.as_dict(),
                "trending": list(field.trending),
                "divine": field.divine,
                "memes": [m.get("name") for m in field.viral_memes],
            }
        self.history.append(snapshot)

    def _fetch_real_pack(self, tick: int) -> Dict[int, EmotionField]:
        if not config.LOCAL_X_WEATHER:
            field = self._fetch_real(tick)
            return {i: EmotionField.from_dict(field.to_dict()) for i in range(config.NUM_BUBBLES)}
        key = resolve_xai_api_key()
        if key:
            _log(f"t={tick} канал: xAI x_search × 7 локальных срезов")
            pack = fetch_via_xai_api_pack(tick, key)
            self.last_channel = "xai-x_search-local"
            for bid, field in pack.items():
                _log(
                    f"t={tick} {config.BUBBLE_NAMES[bid]}: {field.dominant()} "
                    f"I={field.intensity:.2f} {field.source_label}"
                )
            return pack
        _log(f"t={tick} XAI_API_KEY нет — локальные срезы из кэша Grok-инструментов")
        pack = fetch_via_live_cache_pack(tick)
        self.last_channel = "grok-tools-local"
        for bid, field in pack.items():
            _log(
                f"t={tick} {config.BUBBLE_NAMES[bid]}/{config.BUBBLE_LENSES[bid]}: "
                f"{field.dominant()} I={field.intensity:.2f}"
            )
        return pack

    def _fetch_real(self, tick: int) -> EmotionField:
        key = resolve_xai_api_key()
        if key:
            _log(f"t={tick} канал: xAI Responses API + x_search")
            field, posts = fetch_via_xai_api(tick, key)
            self.last_channel = "xai-x_search"
            _log(
                f"t={tick} api ok: {field.dominant()} I={field.intensity:.2f} "
                f"постов={len(posts)} divine={field.divine}"
            )
            return field

        _log(f"t={tick} XAI_API_KEY нет — пробую живой кэш Grok x_keyword_search")
        field, posts, tag = fetch_via_live_cache(tick)
        self.last_channel = f"grok-tools-{tag}"
        _log(
            f"t={tick} cache ok: {field.dominant()} I={field.intensity:.2f} "
            f"постов={len(posts)} {field.source_label}"
        )
        return field


def probe_real_x() -> dict:
    """Короткий самотест каналов. Не запускает симуляцию."""
    report = {
        "api_key_present": bool(resolve_xai_api_key()),
        "cache_exists": LIVE_CACHE_PATH.exists(),
        "api_error": None,
        "api_field": None,
        "cache_field": None,
    }
    key = resolve_xai_api_key()
    if key:
        try:
            field, posts = fetch_via_xai_api(0, key)
            report["api_field"] = field.to_dict()
            report["api_posts"] = len(posts)
            _log("probe: API работает")
        except Exception as exc:
            report["api_error"] = f"{type(exc).__name__}: {exc}"
            _log(f"probe: API ошибка — {report['api_error']}")
    else:
        report["api_error"] = "XAI_API_KEY отсутствует в окружении и .env"
        _log("probe: " + report["api_error"])
    try:
        field, posts, tag = fetch_via_live_cache(0)
        report["cache_field"] = field.to_dict()
        report["cache_posts"] = len(posts)
        report["cache_tag"] = tag
        _log(f"probe: кэш {tag} доминанта={field.dominant()} I={field.intensity:.2f}")
    except Exception as exc:
        report["cache_error"] = f"{type(exc).__name__}: {exc}"
        _log(f"probe: кэш недоступен — {report['cache_error']}")
    try:
        pack = fetch_via_live_cache_pack(0)
        report["local_pack"] = {
            config.BUBBLE_NAMES[i]: {
                "lens": config.BUBBLE_LENSES[i],
                "dominant": pack[i].dominant(),
                "intensity": pack[i].intensity,
            }
            for i in pack
        }
        report["local_dominants"] = sorted({pack[i].dominant() for i in pack})
        _log(f"probe: локальный pack доминанты={report['local_dominants']}")
    except Exception as exc:
        report["local_pack_error"] = f"{type(exc).__name__}: {exc}"
    return report


def fetch_weather_pack(source: XDataSource, tick: int) -> Dict[int, EmotionField]:
    if hasattr(source, "fetch_pack"):
        return source.fetch_pack(tick)  # type: ignore[attr-defined]
    field = source.fetch(tick)
    return {i: EmotionField.from_dict(field.to_dict()) for i in range(config.NUM_BUBBLES)}


def make_x_source(rng: np.random.Generator, real: bool = False) -> XDataSource:
    """Единая точка смены мок → live."""
    mock = MockXDataSource(rng)
    if real:
        source = RealXDataSource(fallback=mock)
        source.enabled = True
        return source
    return mock
