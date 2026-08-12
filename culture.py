"""
Наследственная культура племён и агентов.

Не скрипт цивилизации: культура — набор смещений (мемы, цели,
места, эмоциональный уклон), который смешивается при рождении,
впитывается в племени и частично переживает распад.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence

import numpy as np

import config


def _norm_goals(raw: Dict[str, float]) -> Dict[str, float]:
    out = {g: max(0.02, float(raw.get(g, 0.15))) for g in config.GOALS}
    total = sum(out.values()) or 1.0
    return {g: v / total for g, v in out.items()}


def _clip_bias(raw: Dict[str, float]) -> Dict[str, float]:
    return {e: float(np.clip(raw.get(e, 0.0), -0.35, 0.35)) for e in config.EMOTIONS}


@dataclass
class Landmark:
    x: float
    y: float
    kind: str
    label: str
    tick: int

    def to_dict(self) -> dict:
        return {"x": self.x, "y": self.y, "kind": self.kind, "label": self.label, "tick": self.tick}

    @classmethod
    def from_dict(cls, data: dict) -> "Landmark":
        return cls(**data)


@dataclass
class Culture:
    memes: Dict[str, float] = field(default_factory=dict)
    goal_bias: Dict[str, float] = field(default_factory=dict)
    emotion_bias: Dict[str, float] = field(default_factory=dict)
    landmarks: List[Landmark] = field(default_factory=list)
    origin_tribe: Optional[str] = None
    tribe_name: str = ""
    generation: int = 0

    def __post_init__(self) -> None:
        if not self.goal_bias:
            self.goal_bias = {g: 1.0 / len(config.GOALS) for g in config.GOALS}
        else:
            self.goal_bias = _norm_goals(self.goal_bias)
        self.emotion_bias = _clip_bias(self.emotion_bias)
        self.memes = {k: float(np.clip(v, 0.0, 1.0)) for k, v in self.memes.items() if v > 0.04}
        self.landmarks = list(self.landmarks)[: config.CULTURE_LANDMARK_LIMIT]

    def preferred_goal(self) -> str:
        return max(self.goal_bias, key=self.goal_bias.get)

    def top_memes(self, n: int = 3) -> List[str]:
        return [k for k, _ in sorted(self.memes.items(), key=lambda kv: -kv[1])[:n]]

    def remember_place(self, x: float, y: float, kind: str, label: str, tick: int) -> None:
        self.landmarks.append(Landmark(x, y, kind, label, tick))
        self.landmarks = self.landmarks[-config.CULTURE_LANDMARK_LIMIT :]

    def add_meme(self, name: str, strength: float = 0.55) -> None:
        self.memes[name] = float(np.clip(self.memes.get(name, 0.0) + strength, 0.0, 1.0))
        if len(self.memes) > config.CULTURE_MEME_LIMIT:
            weakest = min(self.memes, key=self.memes.get)
            del self.memes[weakest]

    def nudge_goal(self, goal: str, amount: float = 0.12) -> None:
        self.goal_bias[goal] = self.goal_bias.get(goal, 0.15) + amount
        self.goal_bias = _norm_goals(self.goal_bias)

    def fade(self, factor: float = 0.62) -> "Culture":
        return Culture(
            memes={k: v * factor for k, v in self.memes.items()},
            goal_bias=dict(self.goal_bias),
            emotion_bias={k: v * factor for k, v in self.emotion_bias.items()},
            landmarks=list(self.landmarks),
            origin_tribe=self.origin_tribe,
            tribe_name=self.tribe_name,
            generation=self.generation,
        )

    def absorb(self, other: "Culture", weight: float) -> None:
        w = float(np.clip(weight, 0.0, 1.0))
        if w <= 0:
            return
        for name, val in other.memes.items():
            self.memes[name] = self.memes.get(name, 0.0) * (1 - w) + val * w
        merged_goals = {g: self.goal_bias.get(g, 0.15) * (1 - w) + other.goal_bias.get(g, 0.15) * w for g in config.GOALS}
        self.goal_bias = _norm_goals(merged_goals)
        merged_e = {e: self.emotion_bias.get(e, 0.0) * (1 - w) + other.emotion_bias.get(e, 0.0) * w for e in config.EMOTIONS}
        self.emotion_bias = _clip_bias(merged_e)
        seen = {(lm.kind, round(lm.x, 1), round(lm.y, 1)) for lm in self.landmarks}
        for lm in other.landmarks:
            key = (lm.kind, round(lm.x, 1), round(lm.y, 1))
            if key not in seen:
                self.landmarks.append(lm)
                seen.add(key)
        self.landmarks = self.landmarks[-config.CULTURE_LANDMARK_LIMIT :]
        if other.origin_tribe and not self.origin_tribe:
            self.origin_tribe = other.origin_tribe
            self.tribe_name = other.tribe_name
        self.memes = {k: v for k, v in self.memes.items() if v > 0.04}

    def summary(self) -> str:
        memes = ",".join(self.top_memes()) or "—"
        return f"цель={config.GOAL_RU[self.preferred_goal()]} мемы={memes} места={len(self.landmarks)}"

    def to_dict(self) -> dict:
        return {
            "memes": dict(self.memes),
            "goal_bias": dict(self.goal_bias),
            "emotion_bias": dict(self.emotion_bias),
            "landmarks": [lm.to_dict() for lm in self.landmarks],
            "origin_tribe": self.origin_tribe,
            "tribe_name": self.tribe_name,
            "generation": self.generation,
        }

    @classmethod
    def from_dict(cls, data: Optional[dict]) -> "Culture":
        if not data:
            return cls()
        return cls(
            memes=dict(data.get("memes") or {}),
            goal_bias=dict(data.get("goal_bias") or {}),
            emotion_bias=dict(data.get("emotion_bias") or {}),
            landmarks=[Landmark.from_dict(x) for x in data.get("landmarks") or []],
            origin_tribe=data.get("origin_tribe"),
            tribe_name=data.get("tribe_name") or "",
            generation=int(data.get("generation") or 0),
        )


@dataclass
class Relic:
    """Культурный осадок распавшегося племени."""

    relic_id: str
    x: float
    y: float
    culture: Culture
    created_tick: int
    ttl: int = config.CULTURE_RELIC_TTL
    name: str = ""

    def to_dict(self) -> dict:
        return {
            "relic_id": self.relic_id,
            "x": self.x,
            "y": self.y,
            "culture": self.culture.to_dict(),
            "created_tick": self.created_tick,
            "ttl": self.ttl,
            "name": self.name,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Relic":
        return cls(
            relic_id=data["relic_id"],
            x=data["x"],
            y=data["y"],
            culture=Culture.from_dict(data.get("culture")),
            created_tick=data.get("created_tick", 0),
            ttl=data.get("ttl", config.CULTURE_RELIC_TTL),
            name=data.get("name") or "",
        )


def seed_culture(goal: str, genome: Optional[Dict[str, float]] = None) -> Culture:
    bias = {g: 0.12 for g in config.GOALS}
    bias[goal] = 0.64
    emo = {e: 0.0 for e in config.EMOTIONS}
    if genome:
        for e, v in genome.items():
            emo[e] = float(np.clip((v - 0.2) * 0.4, -0.25, 0.25))
    return Culture(goal_bias=bias, emotion_bias=emo)


def blend_cultures(parts: Sequence[Culture], rng: np.random.Generator, tribe: Optional[Culture] = None) -> Culture:
    if not parts:
        return Culture()
    acc_m: Dict[str, float] = {}
    acc_g = {g: 0.0 for g in config.GOALS}
    acc_e = {e: 0.0 for e in config.EMOTIONS}
    landmarks: List[Landmark] = []
    weight = 1.0 / len(parts)
    for cul in parts:
        for k, v in cul.memes.items():
            acc_m[k] = acc_m.get(k, 0.0) + v * weight
        for g in config.GOALS:
            acc_g[g] += cul.goal_bias.get(g, 0.15) * weight
        for e in config.EMOTIONS:
            acc_e[e] += cul.emotion_bias.get(e, 0.0) * weight
        landmarks.extend(cul.landmarks)
    child = Culture(memes=acc_m, goal_bias=acc_g, emotion_bias=acc_e, landmarks=landmarks[-config.CULTURE_LANDMARK_LIMIT :])
    if tribe is not None:
        child.absorb(tribe, config.CULTURE_TRIBE_WEIGHT)
        child.origin_tribe = tribe.origin_tribe
        child.tribe_name = tribe.tribe_name
    # Вариации — не клон.
    noise = config.CULTURE_INHERIT_NOISE
    child.goal_bias = _norm_goals({g: child.goal_bias[g] + float(rng.normal(0.0, noise)) for g in config.GOALS})
    child.emotion_bias = _clip_bias({e: child.emotion_bias[e] + float(rng.normal(0.0, noise * 0.6)) for e in config.EMOTIONS})
    for name in list(child.memes):
        child.memes[name] = float(np.clip(child.memes[name] + float(rng.normal(0.0, 0.05)), 0.0, 1.0))
        if rng.random() < 0.12:
            del child.memes[name]
    child.generation = max((c.generation for c in parts), default=0) + 1
    return child


def gather_tribe_culture(members: Sequence, tribe_id: str, tribe_name: str, previous: Optional[Culture] = None) -> Culture:
    """Сводка культуры живых членов. Не команда — наблюдение + накопление."""
    cultures = [getattr(a, "culture", None) for a in members]
    cultures = [c for c in cultures if c is not None]
    if not cultures:
        return previous or Culture(origin_tribe=tribe_id, tribe_name=tribe_name)
    acc = blend_cultures(cultures, np.random.default_rng(abs(hash(tribe_id)) % (2**32)))
    if previous:
        acc.absorb(previous, 0.35)
    acc.origin_tribe = tribe_id
    acc.tribe_name = tribe_name
    # Мемы, которые прямо сейчас носят члены.
    for agent in members:
        if getattr(agent, "infected_meme", None):
            acc.add_meme(agent.infected_meme, 0.2)
        acc.nudge_goal(agent.goal, 0.04)
    return acc
