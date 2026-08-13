"""
Эмоции как главный двигатель физики.

Тональность X → силы и модификаторы констант:
  радость     → расширение, энергия, ускорение
  страх       → сжатие, усиление G, тёмная энергия
  гнев        → хаос, взрывы, разрывы
  удивление   → новые частицы / временные законы
  отвращение  → отталкивание, рост энтропии

Сильный всплеск любой эмоции может открыть червоточину
или сменить константы одного пузыря.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

import numpy as np

import config
from physics import PhysicsState, TempLaw


@dataclass
class EmotionField:
    """Нормированный эмоциональный фон одного обновления с X."""

    joy: float = 0.2
    fear: float = 0.2
    anger: float = 0.2
    surprise: float = 0.2
    disgust: float = 0.2
    intensity: float = 0.3
    source_label: str = "calm"
    trending: List[str] = field(default_factory=list)
    viral_memes: List[Dict] = field(default_factory=list)
    divine: bool = False
    divine_reason: str = ""
    posts: List[dict] = field(default_factory=list)

    def as_dict(self) -> Dict[str, float]:
        return {
            "joy": self.joy,
            "fear": self.fear,
            "anger": self.anger,
            "surprise": self.surprise,
            "disgust": self.disgust,
        }

    def dominant(self) -> str:
        return max(self.as_dict(), key=self.as_dict().get)

    def is_burst(self) -> bool:
        return self.intensity >= config.BURST_THRESHOLD

    def distance(self, other: "EmotionField") -> float:
        """L1-расстояние между двумя фонами (0 — идентичны, 2 — противоположны)."""
        return sum(abs(self.as_dict()[name] - other.as_dict()[name]) for name in config.EMOTIONS)

    def to_dict(self) -> dict:
        return {
            "joy": self.joy,
            "fear": self.fear,
            "anger": self.anger,
            "surprise": self.surprise,
            "disgust": self.disgust,
            "intensity": self.intensity,
            "source_label": self.source_label,
            "trending": list(self.trending),
            "viral_memes": list(self.viral_memes),
            "divine": self.divine,
            "divine_reason": self.divine_reason,
            "posts": list(self.posts),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "EmotionField":
        return cls(
            joy=data.get("joy", 0.2),
            fear=data.get("fear", 0.2),
            anger=data.get("anger", 0.2),
            surprise=data.get("surprise", 0.2),
            disgust=data.get("disgust", 0.2),
            intensity=data.get("intensity", 0.3),
            source_label=data.get("source_label", "calm"),
            trending=list(data.get("trending", [])),
            viral_memes=list(data.get("viral_memes", [])),
            divine=data.get("divine", False),
            divine_reason=data.get("divine_reason", ""),
            posts=list(data.get("posts") or []),
        )


def average_fields(fields: List[EmotionField], label: str = "ensemble") -> EmotionField:
    """Сводка по нескольким локальным лентам — только для заголовка дашборда."""
    if not fields:
        return EmotionField(source_label=label)
    acc = {name: 0.0 for name in config.EMOTIONS}
    intensity = 0.0
    divine = False
    reason = ""
    trending: List[str] = []
    memes: List[Dict] = []
    for field in fields:
        for name, value in field.as_dict().items():
            acc[name] += value
        intensity += field.intensity
        if field.divine:
            divine = True
            reason = field.divine_reason or reason
        for tag in field.trending:
            if tag not in trending:
                trending.append(tag)
        for meme in field.viral_memes:
            if meme not in memes:
                memes.append(meme)
    n = float(len(fields))
    components = normalize_components({k: v / n for k, v in acc.items()})
    return EmotionField(
        joy=components["joy"],
        fear=components["fear"],
        anger=components["anger"],
        surprise=components["surprise"],
        disgust=components["disgust"],
        intensity=float(np.clip(intensity / n, 0.15, 1.0)),
        source_label=label,
        trending=trending[:6],
        viral_memes=memes[:3],
        divine=divine,
        divine_reason=reason,
        posts=[p for f in fields for p in f.posts][:8],
    )


def weather_divergence(fields: List[EmotionField]) -> float:
    """Доля уникальных доминант + средняя попарная дистанция."""
    if len(fields) < 2:
        return 0.0
    unique = len({field.dominant() for field in fields}) / len(fields)
    pairs = 0
    dist = 0.0
    for i, a in enumerate(fields):
        for b in fields[i + 1 :]:
            dist += a.distance(b)
            pairs += 1
    mean_d = (dist / pairs) if pairs else 0.0
    return float(0.55 * unique + 0.45 * min(1.0, mean_d))


def normalize_components(raw: Dict[str, float]) -> Dict[str, float]:
    values = {name: max(0.0, float(raw.get(name, 0.0))) for name in config.EMOTIONS}
    total = sum(values.values())
    if total <= 1e-9:
        even = 1.0 / len(config.EMOTIONS)
        return {name: even for name in config.EMOTIONS}
    return {name: values[name] / total for name in config.EMOTIONS}


def apply_emotions_to_physics(
    physics: PhysicsState,
    field: EmotionField,
    flavor: Dict[str, float],
) -> List[str]:
    """
    Пересчитывает модификаторы пузыря по свежему полю.
    Базовые G/радиус/энтропия вкуса пузыря сохраняются как якорь.
    Возвращает текстовые эффекты для лога.
    """
    notes: List[str] = []
    e = field.as_dict()
    intensity = field.intensity

    # Якоря вкуса пузыря.
    g0 = config.BASE_G * flavor.get("g", 1.0)
    r0 = config.BASE_RADIUS * flavor.get("radius", 1.0)
    s0 = config.BASE_ENTROPY * flavor.get("entropy", 1.0)

    # Радость: пространство растёт, энергия прибывает, агенты резвее.
    joy = e["joy"] * intensity
    # Страх: сжатие, G↑, тёмная энергия.
    fear = e["fear"] * intensity
    # Гнев: хаос.
    anger = e["anger"] * intensity
    # Удивление обрабатывается отдельно (частицы/законы).
    surprise = e["surprise"] * intensity
    # Отвращение: отталкивание + энтропия.
    disgust = e["disgust"] * intensity

    physics.expansion = 0.85 * joy - 1.05 * fear
    physics.g = g0 * (1.0 + 1.35 * fear + 0.35 * anger - 0.22 * joy)
    physics.dark_energy = 0.42 * fear
    physics.chaos = 0.95 * anger
    physics.repulsion_field = 0.40 * disgust
    # Радость — небольшой паёк, страх и отвращение ускоряют голод.
    physics.energy_bias = (
        config.JOY_INCOME_SCALE * joy
        - config.FEAR_TAX_SCALE * fear
        - config.DISGUST_TAX_SCALE * disgust
    )
    physics.c = config.BASE_C * (1.0 + 0.32 * joy - 0.22 * fear + 0.14 * surprise)

    # Радиус меняется заметно и быстрее.
    target_r = r0 * (1.0 + 0.48 * joy - 0.42 * fear)
    target_r = max(config.MIN_RADIUS, min(config.MAX_RADIUS, target_r))
    physics.radius += 0.32 * (target_r - physics.radius)

    # Энтропия: естественный рост + отвращение + гнев, радость чуть лечит.
    physics.entropy = max(
        0.0,
        min(
            config.MAX_ENTROPY,
            physics.entropy
            + config.ENTROPY_GROWTH * (1.0 + 2.4 * disgust + 1.1 * anger)
            - 0.004 * joy,
        ),
    )
    # Страх дополнительно «загрязняет» фон.
    physics.entropy = min(config.MAX_ENTROPY, physics.entropy + 0.0015 * fear)

    if joy > 0.25:
        notes.append(f"радость расширяет пространство (r→{physics.radius:.1f})")
    if fear > 0.25:
        notes.append(f"страх усиливает G={physics.g:.3f} и тёмную энергию")
    if anger > 0.25:
        notes.append("гнев вносит хаотические возмущения")
    if disgust > 0.25:
        notes.append("отвращение разгоняет энтропию и отталкивание")
    if surprise > 0.25:
        notes.append("удивление делает законы зыбкими")
    if field.divine:
        notes.append(f"божественный отклик: {field.divine_reason}")
    return notes


def maybe_spawn_temp_law(
    field: EmotionField,
    rng: np.random.Generator,
) -> Optional[TempLaw]:
    """Удивление (или божественное событие) может временно переписать закон."""
    surprise = field.surprise * field.intensity
    if field.divine and rng.random() < 0.85:
        return TempLaw(
            name="divine_clarity",
            ttl=12,
            g_mul=0.72,
            c_mul=1.25,
            entropy_mul=0.55,
            repulsion=0.0,
            description="Упоминание Grok/xAI стабилизирует хаос и ускоряет мысль",
        )
    if surprise < 0.28:
        return None
    if rng.random() > 0.55 + 0.4 * surprise:
        return None
    variants = [
        TempLaw("soft_gravity", 8, g_mul=0.45, description="Гравитация на время ослабла"),
        TempLaw("hard_light", 8, c_mul=0.62, description="Потолок скорости резко упал"),
        TempLaw("negentropy", 10, entropy_mul=0.4, description="Локальный откат энтропии"),
        TempLaw("mirror_charge", 9, repulsion=0.35, description="Все тела временно одноимённо заряжены"),
        TempLaw("runaway_g", 6, g_mul=1.8, description="Всплеск тяготения"),
    ]
    law = variants[int(rng.integers(0, len(variants)))]
    return law


def explosion_kicks(n: int, anger: float, rng: np.random.Generator) -> np.ndarray:
    """Случайные импульсы от гнева. Форма (n, 2)."""
    if n <= 0 or anger <= 0:
        return np.zeros((max(n, 0), 2))
    amp = 0.55 * anger
    return rng.normal(0.0, amp, size=(n, 2))
