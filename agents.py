"""
Агенты мультивселенной.

Поведение складывается из простых локальных правил:
  цель, эмоциональный геном, гомофилия, личное пространство,
  энергия, размножение, смерть.

Цивилизации, войны и технологии НЕ заскриптованы — они могут
только возникнуть как устойчивые структуры из этих правил.
"""

from __future__ import annotations

import math
import uuid
from collections import deque
from dataclasses import dataclass, field
from typing import Deque, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

import config
from culture import Culture, blend_cultures, seed_culture
from physics import PhysicsState, ambient_energy


def _new_id(prefix: str = "A") -> str:
    return f"{prefix}{uuid.uuid4().hex[:8]}"


def random_genome(rng: np.random.Generator) -> Dict[str, float]:
    raw = rng.random(len(config.EMOTIONS))
    raw = raw / raw.sum()
    return {name: float(raw[i]) for i, name in enumerate(config.EMOTIONS)}


def blend_genomes(a: Dict[str, float], b: Dict[str, float], rng: np.random.Generator) -> Dict[str, float]:
    child = {}
    for key in config.EMOTIONS:
        mix = 0.5 * (a.get(key, 0.2) + b.get(key, 0.2))
        mix += float(rng.normal(0.0, 0.06))
        child[key] = max(0.02, mix)
    total = sum(child.values())
    return {k: v / total for k, v in child.items()}


@dataclass
class MemoryEvent:
    tick: int
    kind: str
    text: str

    def to_dict(self) -> dict:
        return {"tick": self.tick, "kind": self.kind, "text": self.text}

    @classmethod
    def from_dict(cls, data: dict) -> "MemoryEvent":
        return cls(**data)


@dataclass
class Agent:
    agent_id: str
    bubble_id: int
    x: float
    y: float
    vx: float = 0.0
    vy: float = 0.0
    mass: float = config.AGENT_MASS
    energy: float = config.AGENT_START_ENERGY
    genome: Dict[str, float] = field(default_factory=dict)
    memory: Deque[MemoryEvent] = field(default_factory=lambda: deque(maxlen=config.MEMORY_SIZE))
    goal: str = "survival"
    alive: bool = True
    age: int = 0
    generation: int = 0
    tribe_id: Optional[str] = None
    parent_ids: Tuple[str, ...] = ()
    visited_cells: List[Tuple[int, int]] = field(default_factory=list)
    last_repro_tick: int = -999
    infected_meme: Optional[str] = None
    meme_ttl: int = 0
    artifacts_made: int = 0
    traveled_wormhole: bool = False
    origin_bubble: int = 0
    last_harm: Optional[str] = None
    death_reason: Optional[str] = None
    culture: Culture = field(default_factory=Culture)
    influenced_posts: List[dict] = field(default_factory=list)

    def remember(self, tick: int, kind: str, text: str) -> None:
        self.memory.append(MemoryEvent(tick, kind, text))

    def feel(self, field: Dict[str, float]) -> Dict[str, float]:
        """Субъективное восприятие = поле * геном * культурный уклон."""
        felt = {}
        for name in config.EMOTIONS:
            gene = 0.35 + 1.30 * self.genome.get(name, 0.2)
            tilt = 1.0 + self.culture.emotion_bias.get(name, 0.0)
            felt[name] = float(field.get(name, 0.0) * gene * tilt)
        return felt

    def dominant_emotion(self) -> str:
        return max(self.genome, key=self.genome.get) if self.genome else "joy"

    def mark_visit(self) -> None:
        cell = (int(self.x // 6), int(self.y // 6))
        if cell not in self.visited_cells:
            self.visited_cells.append(cell)
            if len(self.visited_cells) > 48:
                self.visited_cells = self.visited_cells[-48:]

    def apply_meme(self, meme_name: str, new_goal: str, tick: int) -> bool:
        if self.infected_meme == meme_name:
            self.meme_ttl = config.MEME_TTL
            return False
        old = self.goal
        self.infected_meme = meme_name
        self.meme_ttl = config.MEME_TTL
        self.goal = new_goal
        self.culture.add_meme(meme_name, 0.45)
        self.culture.nudge_goal(new_goal, 0.10)
        self.remember(tick, "meme", f"заражён мемом «{meme_name}»: {old} → {new_goal}")
        return old != new_goal

    def step_metabolism(self, physics: PhysicsState) -> None:
        speed = math.hypot(self.vx, self.vy)
        cost = config.BASE_METABOLISM + config.MOVE_COST * speed
        # Исследователи платят за путь, творцы в покое чуть дешевле дышат.
        if self.goal == "exploration":
            cost *= 1.22
        elif self.goal == "dominance":
            cost *= 1.08
        elif self.goal == "creativity" and speed < 0.22:
            cost *= 0.82
        income = ambient_energy(physics)
        self.energy += income - cost
        self.energy = max(0.0, min(config.AGENT_MAX_ENERGY, self.energy))
        self.age += 1
        if self.meme_ttl > 0:
            self.meme_ttl -= 1
            if self.meme_ttl <= 0:
                self.infected_meme = None

    def can_reproduce(self, tick: int) -> bool:
        leftover = self.energy - config.REPRODUCE_COST
        return (
            self.alive
            and self.energy >= config.REPRODUCE_ENERGY
            and leftover >= config.REPRODUCE_RESERVE
            and self.age >= config.MIN_REPRODUCE_AGE
            and tick - self.last_repro_tick >= config.REPRODUCE_COOLDOWN
        )

    def to_dict(self) -> dict:
        return {
            "agent_id": self.agent_id,
            "bubble_id": self.bubble_id,
            "x": self.x,
            "y": self.y,
            "vx": self.vx,
            "vy": self.vy,
            "mass": self.mass,
            "energy": self.energy,
            "genome": dict(self.genome),
            "memory": [item.to_dict() for item in self.memory],
            "goal": self.goal,
            "alive": self.alive,
            "age": self.age,
            "generation": self.generation,
            "tribe_id": self.tribe_id,
            "parent_ids": list(self.parent_ids),
            "visited_cells": [list(c) for c in self.visited_cells],
            "last_repro_tick": self.last_repro_tick,
            "infected_meme": self.infected_meme,
            "meme_ttl": self.meme_ttl,
            "artifacts_made": self.artifacts_made,
            "traveled_wormhole": self.traveled_wormhole,
            "origin_bubble": self.origin_bubble,
            "last_harm": self.last_harm,
            "death_reason": self.death_reason,
            "culture": self.culture.to_dict(),
            "influenced_posts": list(self.influenced_posts),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Agent":
        memory = deque(
            (MemoryEvent.from_dict(item) for item in data.get("memory", [])),
            maxlen=config.MEMORY_SIZE,
        )
        visited = [tuple(c) for c in data.get("visited_cells", [])]
        return cls(
            agent_id=data["agent_id"],
            bubble_id=data["bubble_id"],
            x=data["x"],
            y=data["y"],
            vx=data.get("vx", 0.0),
            vy=data.get("vy", 0.0),
            mass=data.get("mass", config.AGENT_MASS),
            energy=data.get("energy", config.AGENT_START_ENERGY),
            genome=dict(data.get("genome", {})),
            memory=memory,
            goal=data.get("goal", "survival"),
            alive=data.get("alive", True),
            age=data.get("age", 0),
            generation=data.get("generation", 0),
            tribe_id=data.get("tribe_id"),
            parent_ids=tuple(data.get("parent_ids", [])),
            visited_cells=visited,
            last_repro_tick=data.get("last_repro_tick", -999),
            infected_meme=data.get("infected_meme"),
            meme_ttl=data.get("meme_ttl", 0),
            artifacts_made=data.get("artifacts_made", 0),
            traveled_wormhole=data.get("traveled_wormhole", False),
            origin_bubble=data.get("origin_bubble", data["bubble_id"]),
            last_harm=data.get("last_harm"),
            death_reason=data.get("death_reason"),
            culture=Culture.from_dict(data.get("culture")),
            influenced_posts=list(data.get("influenced_posts") or []),
        )


@dataclass
class Artifact:
    """След творчества агента. Может локально стабилизировать физику."""

    artifact_id: str
    x: float
    y: float
    kind: str
    power: float
    created_tick: int
    author_id: str
    ttl: int = 80

    def to_dict(self) -> dict:
        return {
            "artifact_id": self.artifact_id,
            "x": self.x,
            "y": self.y,
            "kind": self.kind,
            "power": self.power,
            "created_tick": self.created_tick,
            "author_id": self.author_id,
            "ttl": self.ttl,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Artifact":
        return cls(**data)


@dataclass
class Spring:
    """Природный источник энергии. Не артефакт и не цивилизация."""

    x: float
    y: float
    power: float = 1.0

    def to_dict(self) -> dict:
        return {"x": self.x, "y": self.y, "power": self.power}

    @classmethod
    def from_dict(cls, data: dict) -> "Spring":
        return cls(**data)


@dataclass
class Carcass:
    """Остаток агента: свободная энергия, которую можно подобрать."""

    carcass_id: str
    x: float
    y: float
    energy: float
    ttl: int
    cause: str
    agent_id: str

    def to_dict(self) -> dict:
        return {
            "carcass_id": self.carcass_id,
            "x": self.x,
            "y": self.y,
            "energy": self.energy,
            "ttl": self.ttl,
            "cause": self.cause,
            "agent_id": self.agent_id,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Carcass":
        return cls(**data)


@dataclass
class DeathRecord:
    tick: int
    agent_id: str
    reason: str
    goal: str
    tribe_id: Optional[str]
    energy_released: float

    def to_dict(self) -> dict:
        return {
            "tick": self.tick,
            "agent_id": self.agent_id,
            "reason": self.reason,
            "goal": self.goal,
            "tribe_id": self.tribe_id,
            "energy_released": self.energy_released,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "DeathRecord":
        return cls(**data)


class Behavior:
    """Локальные желания агента → ускорение. Никаких скриптов цивилизаций."""

    @staticmethod
    def desired_accel(
        agent: Agent,
        others: Sequence[Agent],
        physics: PhysicsState,
        field: Dict[str, float],
        artifacts: Sequence[Artifact],
        wormhole_mouths: Sequence[Tuple[float, float]],
        rng: np.random.Generator,
        carcasses: Sequence[Carcass] = (),
        springs: Sequence[Spring] = (),
    ) -> Tuple[float, float]:
        ax = 0.0
        ay = 0.0
        felt = agent.feel(field)

        # --- гомофилия и личное пространство ---
        for other in others:
            if other.agent_id == agent.agent_id or not other.alive:
                continue
            dx = other.x - agent.x
            dy = other.y - agent.y
            dist = math.hypot(dx, dy) + 1e-6
            if dist < config.PERSONAL_SPACE:
                push = (config.PERSONAL_SPACE - dist) * 0.35
                ax -= (dx / dist) * push
                ay -= (dy / dist) * push
            elif dist < config.HOMOPHILY_RADIUS:
                similarity = _genome_similarity(agent.genome, other.genome)
                same_goal = 0.25 if other.goal == agent.goal else 0.0
                pull = 0.045 * (similarity + same_goal)
                ax += (dx / dist) * pull
                ay += (dy / dist) * pull

        # Голод перебивает дальние цели: агент идёт к пище, а не к горизонту.
        hungry = agent.energy < config.HUNGER_THRESHOLD
        starving = agent.energy < config.STARVE_THRESHOLD
        effective = agent.goal
        if starving or (hungry and agent.goal == "exploration"):
            effective = "survival"
        elif hungry and agent.goal == "creativity":
            effective = "survival"

        if effective == "survival":
            ax, ay = _steer_survival(agent, others, artifacts, carcasses, springs, ax, ay)
        elif effective == "exploration":
            ax, ay = _steer_exploration(agent, physics, wormhole_mouths, ax, ay)
        elif effective == "dominance":
            ax, ay = _steer_dominance(agent, others, ax, ay)
        elif effective == "creativity":
            ax, ay = _steer_creativity(agent, others, artifacts, ax, ay)

        # Культурные места тянут мягко — «мы здесь уже были».
        for lm in agent.culture.landmarks:
            dx, dy = lm.x - agent.x, lm.y - agent.y
            dist = math.hypot(dx, dy) + 1e-6
            if dist < 22:
                ax += (dx / dist) * config.CULTURE_LANDMARK_PULL
                ay += (dy / dist) * config.CULTURE_LANDMARK_PULL

        # --- субъективные эмоции как силы ---
        # Радость разгоняет наружу, страх тянет к центру, гнев трясёт,
        # отвращение отталкивает от ближайших, удивление даёт случайный рывок.
        r = math.hypot(agent.x, agent.y) + 1e-6
        nx, ny = agent.x / r, agent.y / r
        joy = felt.get("joy", 0.0)
        fear = felt.get("fear", 0.0)
        anger = felt.get("anger", 0.0)
        surprise = felt.get("surprise", 0.0)
        disgust = felt.get("disgust", 0.0)

        ax += nx * joy * 0.42
        ay += ny * joy * 0.42
        # Страх: к центру и «замереть».
        ax -= nx * fear * 0.55
        ay -= ny * fear * 0.55
        agent.vx *= max(0.55, 1.0 - 0.35 * fear)
        agent.vy *= max(0.55, 1.0 - 0.35 * fear)
        # Радость: разгон.
        agent.vx *= 1.0 + 0.18 * joy
        agent.vy *= 1.0 + 0.18 * joy
        ax += float(rng.normal(0.0, 0.38 * anger + 1e-6))
        ay += float(rng.normal(0.0, 0.38 * anger + 1e-6))
        ax += float(rng.normal(0.0, 0.12 * surprise + 1e-6))
        ay += float(rng.normal(0.0, 0.12 * surprise + 1e-6))

        nearest = _nearest(agent, others)
        if nearest is not None:
            dx = nearest.x - agent.x
            dy = nearest.y - agent.y
            dist = math.hypot(dx, dy) + 1e-6
            ax -= (dx / dist) * disgust * 0.30
            ay -= (dy / dist) * disgust * 0.30

        # Глобальное отталкивание поля (отвращение пузыря).
        extra = physics.extra_repulsion()
        if extra > 0 and nearest is not None:
            dx = nearest.x - agent.x
            dy = nearest.y - agent.y
            dist = math.hypot(dx, dy) + 1e-6
            ax -= (dx / dist) * extra
            ay -= (dy / dist) * extra

        return ax, ay


def _genome_similarity(a: Dict[str, float], b: Dict[str, float]) -> float:
    acc = 0.0
    for key in config.EMOTIONS:
        acc += abs(a.get(key, 0.0) - b.get(key, 0.0))
    return max(0.0, 1.0 - acc)  # 1 = идентичны


def _nearest(agent: Agent, others: Sequence[Agent]) -> Optional[Agent]:
    best = None
    best_d = 1e9
    for other in others:
        if other.agent_id == agent.agent_id or not other.alive:
            continue
        d = math.hypot(other.x - agent.x, other.y - agent.y)
        if d < best_d:
            best_d = d
            best = other
    return best


def _steer_survival(
    agent: Agent,
    others: Sequence[Agent],
    artifacts: Sequence[Artifact],
    carcasses: Sequence[Carcass],
    springs: Sequence[Spring],
    ax: float,
    ay: float,
) -> Tuple[float, float]:
    # К еде: туша > скважина > артефакт.
    best_food = None
    best_score = 0.0
    for body in carcasses:
        if body.energy <= 0.4:
            continue
        dist = math.hypot(body.x - agent.x, body.y - agent.y) + 1e-6
        score = body.energy / dist
        if score > best_score:
            best_score = score
            best_food = (body.x, body.y, 0.28)
    for spring in springs:
        dist = math.hypot(spring.x - agent.x, spring.y - agent.y) + 1e-6
        score = (2.4 * spring.power) / dist
        if score > best_score:
            best_score = score
            best_food = (spring.x, spring.y, 0.22)
    if best_food is None:
        for art in artifacts:
            dist = math.hypot(art.x - agent.x, art.y - agent.y) + 1e-6
            if dist < 20:
                score = art.power / dist
                if score > best_score:
                    best_score = score
                    best_food = (art.x, art.y, 0.16 * art.power)
    if best_food is not None:
        dx, dy = best_food[0] - agent.x, best_food[1] - agent.y
        dist = math.hypot(dx, dy) + 1e-6
        ax += (dx / dist) * best_food[2]
        ay += (dy / dist) * best_food[2]
    for other in others:
        if not other.alive or other.agent_id == agent.agent_id:
            continue
        dx, dy = other.x - agent.x, other.y - agent.y
        dist = math.hypot(dx, dy) + 1e-6
        if other.goal == "dominance" and other.energy > agent.energy and dist < 14:
            ax -= (dx / dist) * 0.18
            ay -= (dy / dist) * 0.18
        elif other.tribe_id and other.tribe_id == agent.tribe_id and dist < 12:
            ax += (dx / dist) * 0.07
            ay += (dy / dist) * 0.07
    if agent.energy < config.STARVE_THRESHOLD:
        r = math.hypot(agent.x, agent.y) + 1e-6
        ax -= (agent.x / r) * 0.06
        ay -= (agent.y / r) * 0.06
    return ax, ay


def _steer_exploration(
    agent: Agent,
    physics: PhysicsState,
    mouths: Sequence[Tuple[float, float]],
    ax: float,
    ay: float,
) -> Tuple[float, float]:
    # Тяга к периферии и к ещё не посещённым квадрантам.
    r = math.hypot(agent.x, agent.y) + 1e-6
    target_r = physics.radius * 0.78
    ax += (agent.x / r) * 0.07 * (1.0 if r < target_r else -0.4)
    ay += (agent.y / r) * 0.07 * (1.0 if r < target_r else -0.4)
    # Предпочитаем угол, который реже посещали.
    angle = math.atan2(agent.y, agent.x) + 0.35
    ax += math.cos(angle) * 0.05
    ay += math.sin(angle) * 0.05
    for mx, my in mouths:
        dx, dy = mx - agent.x, my - agent.y
        dist = math.hypot(dx, dy) + 1e-6
        if dist < 22:
            ax += (dx / dist) * 0.20
            ay += (dy / dist) * 0.20
    return ax, ay


def _steer_dominance(agent: Agent, others: Sequence[Agent], ax: float, ay: float) -> Tuple[float, float]:
    target = None
    best = 1e9
    for other in others:
        if not other.alive or other.agent_id == agent.agent_id:
            continue
        if other.energy >= agent.energy:
            continue
        d = math.hypot(other.x - agent.x, other.y - agent.y)
        if d < best:
            best = d
            target = other
    if target is not None:
        dx, dy = target.x - agent.x, target.y - agent.y
        dist = math.hypot(dx, dy) + 1e-6
        ax += (dx / dist) * 0.18
        ay += (dy / dist) * 0.18
        if dist < config.HUNT_RANGE:
            steal = min(config.HUNT_STEAL, target.energy)
            target.energy = max(0.0, target.energy - steal)
            target.last_harm = "охота"
            gained = steal * config.HUNT_EFFICIENCY
            agent.energy = min(config.AGENT_MAX_ENERGY, agent.energy + gained - config.HUNT_COST)
    return ax, ay


def _steer_creativity(
    agent: Agent,
    others: Sequence[Agent],
    artifacts: Sequence[Artifact],
    ax: float,
    ay: float,
) -> Tuple[float, float]:
    # Творцы сбиваются в тихие зоны и к уже существующим артефактам.
    for art in artifacts:
        dx, dy = art.x - agent.x, art.y - agent.y
        dist = math.hypot(dx, dy) + 1e-6
        if dist < 16:
            ax += (dx / dist) * 0.10
            ay += (dy / dist) * 0.10
    for other in others:
        if other.alive and other.goal == "creativity" and other.agent_id != agent.agent_id:
            dx, dy = other.x - agent.x, other.y - agent.y
            dist = math.hypot(dx, dy) + 1e-6
            if 3 < dist < 14:
                ax += (dx / dist) * 0.08
                ay += (dy / dist) * 0.08
    # Замедление — творчество любит покой.
    ax -= agent.vx * 0.08
    ay -= agent.vy * 0.08
    return ax, ay


def spawn_agent(
    bubble_id: int,
    rng: np.random.Generator,
    radius: float,
    goal: Optional[str] = None,
    generation: int = 0,
    parents: Tuple[str, ...] = (),
    genome: Optional[Dict[str, float]] = None,
    energy: Optional[float] = None,
) -> Agent:
    ang = float(rng.uniform(0.0, 2.0 * math.pi))
    rad = float(rng.uniform(0.15, 0.72) * radius)
    chosen_goal = goal or str(rng.choice(config.GOALS))
    if energy is None:
        energy = float(rng.uniform(config.AGENT_START_ENERGY_MIN, config.AGENT_START_ENERGY_MAX))
    gnm = genome or random_genome(rng)
    agent = Agent(
        agent_id=_new_id("A"),
        bubble_id=bubble_id,
        x=math.cos(ang) * rad,
        y=math.sin(ang) * rad,
        vx=float(rng.normal(0.0, 0.12)),
        vy=float(rng.normal(0.0, 0.12)),
        genome=gnm,
        goal=chosen_goal,
        generation=generation,
        parent_ids=parents,
        energy=energy,
        origin_bubble=bubble_id,
        culture=seed_culture(chosen_goal, gnm),
    )
    return agent


def try_reproduce(
    a: Agent,
    b: Agent,
    tick: int,
    rng: np.random.Generator,
    bubble_id: int,
) -> Optional[Agent]:
    if a.agent_id == b.agent_id:
        return None
    if not (a.can_reproduce(tick) and b.can_reproduce(tick)):
        return None
    dist = math.hypot(a.x - b.x, a.y - b.y)
    if dist > config.REPRODUCE_DISTANCE:
        return None
    # Слишком разные геномы размножаются реже — но не запрещены.
    sim = _genome_similarity(a.genome, b.genome)
    if rng.random() > 0.35 + 0.55 * sim:
        return None

    child_genome = blend_genomes(a.genome, b.genome, rng)
    # Цель ребёнка — чаще как у более энергичного родителя, иногда мутация.
    parent_goal = a.goal if a.energy >= b.energy else b.goal
    tribe_culture = None
    if a.culture.origin_tribe and a.culture.origin_tribe == b.culture.origin_tribe:
        tribe_culture = Culture(
            memes={**a.culture.memes, **b.culture.memes},
            goal_bias=a.culture.goal_bias,
            emotion_bias=a.culture.emotion_bias,
            origin_tribe=a.culture.origin_tribe,
            tribe_name=a.culture.tribe_name,
        )
    inherited = blend_cultures([a.culture, b.culture], rng, tribe=tribe_culture)
    if rng.random() < 0.40:
        child_goal = inherited.preferred_goal()
    else:
        child_goal = parent_goal if rng.random() > 0.18 else str(rng.choice(config.GOALS))
    inherited.nudge_goal(child_goal, 0.08)
    child = Agent(
        agent_id=_new_id("C"),
        bubble_id=bubble_id,
        x=(a.x + b.x) * 0.5 + float(rng.normal(0.0, 0.4)),
        y=(a.y + b.y) * 0.5 + float(rng.normal(0.0, 0.4)),
        vx=(a.vx + b.vx) * 0.25,
        vy=(a.vy + b.vy) * 0.25,
        genome=child_genome,
        goal=child_goal,
        energy=config.CHILD_ENERGY,
        generation=max(a.generation, b.generation) + 1,
        parent_ids=(a.agent_id, b.agent_id),
        origin_bubble=bubble_id,
        culture=inherited,
    )
    a.energy -= config.REPRODUCE_COST
    b.energy -= config.REPRODUCE_COST
    a.last_repro_tick = tick
    b.last_repro_tick = tick
    a.remember(tick, "birth", f"потомок {child.agent_id}")
    b.remember(tick, "birth", f"потомок {child.agent_id}")
    child.remember(
        tick,
        "culture",
        f"унаследовал {inherited.summary()} от {a.agent_id}+{b.agent_id}",
    )
    return child
