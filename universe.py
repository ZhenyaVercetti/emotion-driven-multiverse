"""
Пузыри, червоточины и оркестратор мультивселенной.

Один шаг времени = 1 космический час.
Каждые 15 тиков подтягивается свежее эмоциональное поле с X.
"""

from __future__ import annotations

import math
import uuid
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

import config
from agents import Agent, Artifact, Behavior, Carcass, DeathRecord, Spring, spawn_agent, try_reproduce
from culture import Culture, Relic, gather_tribe_culture
from emotions import EmotionField, apply_emotions_to_physics, average_fields, explosion_kicks, maybe_spawn_temp_law, weather_divergence
from story import StoryReel, narrate_event
from events import EmergentDetector, EventLog
from physics import Integrator, Particle, PhysicsState, local_overload
from x_data import XDataSource, fetch_weather_pack, make_x_source


def _sid(prefix: str) -> str:
    return f"{prefix}{uuid.uuid4().hex[:6]}"


@dataclass
class Wormhole:
    wormhole_id: str
    a: int
    b: int
    ax: float
    ay: float
    bx: float
    by: float
    ttl: int
    intensity: float
    opened_tick: int

    def connects(self, bubble_id: int) -> bool:
        return bubble_id in (self.a, self.b)

    def other(self, bubble_id: int) -> int:
        if bubble_id == self.a:
            return self.b
        if bubble_id == self.b:
            return self.a
        raise ValueError(f"пузырь {bubble_id} не подключён к туннелю {self.wormhole_id}")

    def mouth(self, bubble_id: int) -> Optional[Tuple[float, float]]:
        if bubble_id == self.a:
            return (self.ax, self.ay)
        if bubble_id == self.b:
            return (self.bx, self.by)
        return None

    def to_dict(self) -> dict:
        return {
            "wormhole_id": self.wormhole_id,
            "a": self.a,
            "b": self.b,
            "ax": self.ax,
            "ay": self.ay,
            "bx": self.bx,
            "by": self.by,
            "ttl": self.ttl,
            "intensity": self.intensity,
            "opened_tick": self.opened_tick,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Wormhole":
        return cls(**data)


@dataclass
class Tribe:
    tribe_id: str
    member_ids: List[str]
    born_tick: int
    age: int = 0
    is_civilization: bool = False
    name: str = ""
    culture: Culture = field(default_factory=Culture)

    def to_dict(self) -> dict:
        return {
            "tribe_id": self.tribe_id,
            "member_ids": list(self.member_ids),
            "born_tick": self.born_tick,
            "age": self.age,
            "is_civilization": self.is_civilization,
            "name": self.name,
            "culture": self.culture.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Tribe":
        payload = dict(data)
        payload["culture"] = Culture.from_dict(payload.get("culture"))
        return cls(**payload)


class SocialGraph:
    """
    Детектор групп. Не управляет агентами, только замечает,
    что они достаточно долго стоят рядом.
    """

    def __init__(self) -> None:
        self.bonds: Dict[Tuple[str, str], int] = {}
        self.known: Dict[str, Tribe] = {}
        self.shed_relics: List[Relic] = []

    def observe(
        self,
        agents: Sequence[Agent],
        tick: int,
        artifacts: Sequence[Artifact],
        recently_dead: Optional[Sequence[str]] = None,
    ) -> List[str]:
        notes: List[str] = []
        alive = [a for a in agents if a.alive]
        dead_ids = set(recently_dead or ())
        # Обновляем пары.
        seen_pairs = set()
        for i, a in enumerate(alive):
            for b in alive[i + 1 :]:
                dist = math.hypot(a.x - b.x, a.y - b.y)
                key = (a.agent_id, b.agent_id) if a.agent_id < b.agent_id else (b.agent_id, a.agent_id)
                if dist <= config.BOND_DISTANCE:
                    self.bonds[key] = self.bonds.get(key, 0) + 1
                    seen_pairs.add(key)
                else:
                    if key in self.bonds:
                        self.bonds[key] = max(0, self.bonds[key] - 1)
                        if self.bonds[key] == 0:
                            del self.bonds[key]

        # Компоненты связности по устойчивым связям.
        adj: Dict[str, set] = {a.agent_id: set() for a in alive}
        for (u, v), age in self.bonds.items():
            if age >= config.BOND_TICKS and u in adj and v in adj:
                adj[u].add(v)
                adj[v].add(u)

        visited = set()
        components: List[List[str]] = []
        for aid in adj:
            if aid in visited:
                continue
            stack = [aid]
            comp = []
            visited.add(aid)
            while stack:
                cur = stack.pop()
                comp.append(cur)
                for nxt in adj[cur]:
                    if nxt not in visited:
                        visited.add(nxt)
                        stack.append(nxt)
            components.append(comp)

        live_ids = {a.agent_id for a in alive}
        previous_tribe = {a.agent_id: a.tribe_id for a in alive}
        # Снимаем метки, затем навешиваем заново.
        for agent in alive:
            agent.tribe_id = None

        still = {}
        for comp in components:
            if len(comp) < config.TRIBE_MIN_SIZE:
                continue
            # Пытаемся продолжить существующее племя.
            matched = None
            for tribe in self.known.values():
                overlap = set(tribe.member_ids) & set(comp)
                if len(overlap) >= 2:
                    matched = tribe
                    break
            if matched is None:
                matched = Tribe(
                    tribe_id=_sid("T"),
                    member_ids=list(comp),
                    born_tick=tick,
                    name=_tribe_name(len(self.known) + 1),
                )
                members = [a for a in alive if a.agent_id in comp]
                matched.culture = gather_tribe_culture(members, matched.tribe_id, matched.name)
                notes.append(
                    f"собралось племя {matched.name} ({len(comp)} агентов, "
                    f"культура: {matched.culture.summary()})"
                )
            else:
                matched.member_ids = list(comp)
                matched.age += 1
                members = [a for a in alive if a.agent_id in comp]
                matched.culture = gather_tribe_culture(members, matched.tribe_id, matched.name, matched.culture)
            still[matched.tribe_id] = matched
            for aid in comp:
                for agent in alive:
                    if agent.agent_id == aid:
                        joining = previous_tribe.get(agent.agent_id) != matched.tribe_id
                        agent.tribe_id = matched.tribe_id
                        if joining:
                            agent.culture.absorb(matched.culture, config.CULTURE_JOIN_ABSORB)
                            agent.culture.origin_tribe = matched.tribe_id
                            agent.culture.tribe_name = matched.name
                        else:
                            agent.culture.absorb(matched.culture, config.CULTURE_ABSORB)

            has_art = bool(artifacts)
            if (
                not matched.is_civilization
                and len(comp) >= config.CIV_MIN_SIZE
                and matched.age >= config.CIV_MIN_AGE
                and (has_art or not config.CIV_NEED_ARTIFACT)
            ):
                matched.is_civilization = True
                notes.append(
                    f"племя {matched.name} стало цивилизацией "
                    f"(возраст {matched.age}, размер {len(comp)}, артефакты={len(artifacts)})"
                )

        for tribe in self.known.values():
            if tribe.tribe_id in still:
                continue
            lost = [mid for mid in tribe.member_ids if mid in dead_ids]
            kind = "цивилизация" if tribe.is_civilization else "племя"
            verb = "распалась" if kind == "цивилизация" else "распалось"
            if lost:
                notes.append(
                    f"{kind} {tribe.name} {verb} после гибели {len(lost)} членов"
                )
            else:
                notes.append(f"{kind} {tribe.name} {verb} (члены разошлись)")
            xs = []
            ys = []
            for agent in agents:
                if agent.agent_id in tribe.member_ids:
                    xs.append(agent.x)
                    ys.append(agent.y)
            cx = sum(xs) / len(xs) if xs else 0.0
            cy = sum(ys) / len(ys) if ys else 0.0
            relic = Relic(
                relic_id=_sid("L"),
                x=cx,
                y=cy,
                culture=tribe.culture.fade(0.7),
                created_tick=tick,
                name=tribe.name,
            )
            self.shed_relics.append(relic)
            notes.append(
                f"культура «{tribe.name}» осела в реликвии {relic.relic_id} "
                f"({relic.culture.summary()})"
            )

        self.known = still
        # Чистим мёртвые связи.
        self.bonds = {
            k: v for k, v in self.bonds.items()
            if k[0] in live_ids and k[1] in live_ids
        }
        return notes

    def tribes(self) -> List[Tribe]:
        return list(self.known.values())

    def civilizations(self) -> List[Tribe]:
        return [t for t in self.known.values() if t.is_civilization]

    def to_dict(self) -> dict:
        return {
            "bonds": [{"a": k[0], "b": k[1], "age": v} for k, v in self.bonds.items()],
            "known": [t.to_dict() for t in self.known.values()],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "SocialGraph":
        g = cls()
        for item in data.get("bonds", []):
            key = (item["a"], item["b"]) if item["a"] < item["b"] else (item["b"], item["a"])
            g.bonds[key] = item["age"]
        for item in data.get("known", []):
            tribe = Tribe.from_dict(item)
            g.known[tribe.tribe_id] = tribe
        return g


def _tribe_name(n: int) -> str:
    names = (
        "Искры", "Корни", "Своды", "Зыбь", "Горн", "Тишь",
        "Рой", "Кромка", "Жила", "Парус", "Узел", "Зов",
    )
    return names[(n - 1) % len(names)] + ("" if n <= len(names) else f"-{n}")


class Bubble:
    def __init__(self, bubble_id: int, rng: np.random.Generator):
        self.bubble_id = bubble_id
        self.name = config.BUBBLE_NAMES[bubble_id]
        self.flavor = dict(config.BUBBLE_FLAVOR[bubble_id])
        self.physics = PhysicsState(
            g=config.BASE_G * self.flavor["g"],
            radius=config.BASE_RADIUS * self.flavor["radius"],
            entropy=config.BASE_ENTROPY * self.flavor["entropy"],
        )
        self.agents: List[Agent] = []
        self.particles: List[Particle] = []
        self.artifacts: List[Artifact] = []
        self.carcasses: List[Carcass] = []
        self.springs: List[Spring] = []
        self.relics: List[Relic] = []
        self.social = SocialGraph()
        self.field = EmotionField()
        self.collapsed = False
        self.deaths = 0
        self.births = 0
        self.death_causes: Dict[str, int] = {k: 0 for k in config.DEATH_REASONS}
        self.death_log: List[DeathRecord] = []
        self.pin_ttl: int = 0
        self._seed_spring(rng)
        self._seed_agents(rng)

    def _seed_spring(self, rng: np.random.Generator) -> None:
        ang = float(rng.uniform(0.0, 2.0 * math.pi))
        rad = float(rng.uniform(0.12, 0.38) * self.physics.radius)
        self.springs = [
            Spring(
                x=math.cos(ang) * rad,
                y=math.sin(ang) * rad,
                power=config.SPRING_POWER,
            )
        ]

    def _seed_agents(self, rng: np.random.Generator) -> None:
        # Ровно 5 агентов, по возможности разные цели — чтобы старт не был одноцветным.
        goals = list(config.GOALS) + [str(rng.choice(config.GOALS))]
        rng.shuffle(goals)
        for i in range(config.AGENTS_PER_BUBBLE):
            agent = spawn_agent(self.bubble_id, rng, self.physics.radius, goal=goals[i])
            self.agents.append(agent)

    def alive_agents(self) -> List[Agent]:
        return [a for a in self.agents if a.alive]

    def add_agent(self, rng: np.random.Generator, goal: Optional[str] = None) -> Optional[Agent]:
        if len(self.alive_agents()) >= config.MAX_AGENTS_PER_BUBBLE:
            return None
        agent = spawn_agent(self.bubble_id, rng, self.physics.radius, goal=goal)
        self.agents.append(agent)
        return agent

    def tick(
        self,
        tick: int,
        rng: np.random.Generator,
        wormholes: Sequence[Wormhole],
        log: EventLog,
    ) -> List[Tuple[Agent, Wormhole]]:
        """Один час жизни пузыря. Возвращает агентов, упавших в туннель."""
        transfers: List[Tuple[Agent, Wormhole]] = []
        if self.collapsed:
            return transfers

        alive = self.alive_agents()
        if not alive:
            self.collapsed = True
            log.add(tick, "collapse", "пузырь опустел — локальный коллапс", self.name)
            return transfers

        # Временные законы стареют.
        self.physics.temp_laws = [law for law in self.physics.temp_laws if law.tick()]

        # --- физика ---
        xs = [a.x for a in alive]
        ys = [a.y for a in alive]
        masses = [a.mass for a in alive]
        gax, gay = Integrator.gravity_accelerations(xs, ys, masses, self.physics.effective_g())

        mouths = [m for wh in wormholes if (m := wh.mouth(self.bubble_id)) is not None]
        kicks = explosion_kicks(len(alive), self.physics.chaos, rng)
        c = self.physics.effective_c()

        # Тёмная энергия — дополнительное ускорение к центру.
        for i, agent in enumerate(alive):
            ax, ay = float(gax[i]), float(gay[i])
            bx, by = Behavior.desired_accel(
                agent, alive, self.physics, self.field.as_dict(),
                self.artifacts, mouths, rng, self.carcasses, self.springs,
            )
            ax += bx
            ay += by
            ax += float(kicks[i, 0])
            ay += float(kicks[i, 1])
            r = math.hypot(agent.x, agent.y) + 1e-6
            ax -= (agent.x / r) * self.physics.dark_energy
            ay -= (agent.y / r) * self.physics.dark_energy

            # Лёгкое влияние артефактов на локальную стабильность: гасят хаос.
            for art in self.artifacts:
                d = math.hypot(art.x - agent.x, art.y - agent.y)
                if d < 8:
                    ax *= 1.0 - 0.15 * art.power
                    ay *= 1.0 - 0.15 * art.power

            agent.vx += ax
            agent.vy += ay
            agent.vx, agent.vy = Integrator.limit_speed(agent.vx, agent.vy, c)
            agent.x += agent.vx
            agent.y += agent.vy
            agent.x, agent.y, agent.vx, agent.vy = Integrator.apply_boundary(
                agent.x, agent.y, agent.vx, agent.vy, self.physics.radius
            )
            agent.step_metabolism(self.physics)
            agent.mark_visit()
            self._sip_environment(agent)

            overload = local_overload(ax, ay)
            if overload > config.CRUSH_GRAVITY:
                self._kill(agent, tick, log, "перегрузка")
            elif agent.energy <= config.DEATH_ENERGY:
                reason = "охота" if agent.last_harm == "охота" else "истощение"
                self._kill(agent, tick, log, reason)
            else:
                agent.last_harm = None

        # Гневные разрывы пространства: шанс мгновенно потерять агента на периферии.
        if self.physics.chaos > 0.35 and rng.random() < 0.04 * self.physics.chaos:
            rim = [a for a in self.alive_agents() if math.hypot(a.x, a.y) > self.physics.radius * 0.8]
            if rim:
                victim = rim[int(rng.integers(0, len(rim)))]
                self._kill(victim, tick, log, "разрыв пространства")

        # --- размножение ---
        current = self.alive_agents()
        newborns: List[Agent] = []
        if len(current) < config.MAX_AGENTS_PER_BUBBLE:
            for i, a in enumerate(current):
                for b in current[i + 1 :]:
                    if len(current) + len(newborns) >= config.MAX_AGENTS_PER_BUBBLE:
                        break
                    child = try_reproduce(a, b, tick, rng, self.bubble_id)
                    if child is not None:
                        newborns.append(child)
                        self.births += 1
                        log.add(
                            tick,
                            "birth",
                            f"{a.agent_id}+{b.agent_id} → {child.agent_id} "
                            f"(поколение {child.generation}, цель {config.GOAL_RU[child.goal]})",
                            self.name,
                        )
                        log.add(
                            tick,
                            "culture",
                            f"{child.agent_id} унаследовал {child.culture.summary()} "
                            f"(ген.культуры {child.culture.generation})",
                            self.name,
                        )
        self.agents.extend(newborns)

        # --- творчество ---
        for agent in self.alive_agents():
            if agent.goal != "creativity":
                continue
            if agent.energy < config.ARTIFACT_MIN_ENERGY or math.hypot(agent.vx, agent.vy) > 0.35:
                continue
            if rng.random() > 0.07:
                continue
            if len(self.artifacts) >= 10:
                continue
            leftover = agent.energy - config.ARTIFACT_COST
            if leftover < config.STARVE_THRESHOLD:
                continue
            art = Artifact(
                artifact_id=_sid("R"),
                x=agent.x,
                y=agent.y,
                kind="well" if rng.random() < 0.6 else "beacon",
                power=float(0.4 + 0.6 * rng.random()),
                created_tick=tick,
                author_id=agent.agent_id,
            )
            self.artifacts.append(art)
            agent.artifacts_made += 1
            agent.energy = leftover
            agent.remember(tick, "artifact", f"создал {art.kind} {art.artifact_id}")
            log.add(tick, "artifact", f"{agent.agent_id} создал артефакт {art.kind} (−{config.ARTIFACT_COST:.0f}E)", self.name)
            agent.culture.remember_place(art.x, art.y, art.kind, art.artifact_id, tick)
            if agent.tribe_id and agent.tribe_id in self.social.known:
                self.social.known[agent.tribe_id].culture.remember_place(art.x, art.y, art.kind, art.artifact_id, tick)
            if art.kind == "well":
                self.physics.entropy = max(0.0, self.physics.entropy - 0.015 * art.power)

        self.artifacts = [art for art in self.artifacts if art.ttl > 0]
        for art in self.artifacts:
            art.ttl -= 1

        self._age_carcasses()

        # --- частицы удивления ---
        self._step_particles()

        # --- мемы ---
        self._spread_memes(tick, log)

        # --- червоточины ---
        for agent in list(self.alive_agents()):
            for wh in wormholes:
                mouth = wh.mouth(self.bubble_id)
                if mouth is None:
                    continue
                mx, my = mouth
                if math.hypot(agent.x - mx, agent.y - my) <= config.WORMHOLE_MOUTH_RADIUS:
                    transfers.append((agent, wh))
                    break

        # --- социум ---
        just_dead = [rec.agent_id for rec in self.death_log if rec.tick == tick]
        for note in self.social.observe(self.agents, tick, self.artifacts, just_dead):
            if "стало цивилизацией" in note:
                kind = "civilization"
            elif "осела в реликвии" in note:
                kind = "culture"
            elif "распал" in note:
                kind = "shatter"
            else:
                kind = "tribe"
            emergent = kind in {"civilization", "shatter"} and "гибели" in note or kind == "civilization"
            log.add(tick, kind, note, self.name, emergent=bool(emergent))
        for relic in self.social.shed_relics:
            self.relics.append(relic)
        self.social.shed_relics = []
        self._tick_relics()

        if not self.alive_agents() and not self.collapsed:
            self.collapsed = True
            log.add(tick, "collapse", "последний агент погиб — коллапс пузыря", self.name)

        return transfers

    def ingest_field(self, field: EmotionField, tick: int, rng: np.random.Generator, log: EventLog) -> None:
        if self.pin_ttl > 0:
            self.pin_ttl -= 1
            log.add(tick, "pin", f"эмоция закреплена ещё на {self.pin_ttl} тиков", self.name)
            return
        self.field = field
        for agent in self.alive_agents():
            agent.influenced_posts = list(field.posts[:5])
        notes = apply_emotions_to_physics(self.physics, field, self.flavor)
        for note in notes:
            log.add(tick, "emotion", note, self.name)

        law = maybe_spawn_temp_law(field, rng)
        if law is not None:
            self.physics.temp_laws.append(law)
            log.add(tick, "law", f"временный закон «{law.name}»: {law.description}", self.name)

        if field.surprise * field.intensity > 0.28 and rng.random() < 0.7:
            self._spawn_surprise_particles(rng, tick, log)

        if field.divine:
            self._divine_event(tick, rng, log, field.divine_reason)

        for meme in field.viral_memes:
            self._seed_meme(tick, meme, rng, log)

    def _spawn_surprise_particles(self, rng: np.random.Generator, tick: int, log: EventLog) -> None:
        n = int(rng.integers(2, 6))
        for _ in range(n):
            if len(self.particles) >= config.MAX_PARTICLES_PER_BUBBLE:
                break
            ang = float(rng.uniform(0, 2 * math.pi))
            rad = float(rng.uniform(0.1, 0.7) * self.physics.radius)
            self.particles.append(
                Particle(
                    x=math.cos(ang) * rad,
                    y=math.sin(ang) * rad,
                    vx=float(rng.normal(0, 0.4)),
                    vy=float(rng.normal(0, 0.4)),
                    energy=float(rng.uniform(4, 12)),
                    ttl=config.PARTICLE_TTL,
                    kind="spark",
                )
            )
        log.add(tick, "particle", f"удивление породило {n} новых частиц", self.name)

    def _step_particles(self) -> None:
        remain = []
        alive = self.alive_agents()
        for p in self.particles:
            p.x += p.vx
            p.y += p.vy
            p.ttl -= 1
            # Агент может «съесть» искру.
            eaten = False
            for agent in alive:
                if math.hypot(agent.x - p.x, agent.y - p.y) < 1.8:
                    agent.energy = min(config.AGENT_MAX_ENERGY, agent.energy + p.energy)
                    eaten = True
                    break
            if not eaten and p.ttl > 0:
                r = math.hypot(p.x, p.y)
                if r < self.physics.radius * 1.05:
                    remain.append(p)
        self.particles = remain

    def _seed_meme(self, tick: int, meme: dict, rng: np.random.Generator, log: EventLog) -> None:
        alive = self.alive_agents()
        if not alive:
            return
        carrier = alive[int(rng.integers(0, len(alive)))]
        if carrier.apply_meme(meme["name"], meme["goal"], tick):
            log.add(
                tick,
                "meme",
                f"{carrier.agent_id} заражён вирусом «{meme['name']}» → {config.GOAL_RU[meme['goal']]}",
                self.name,
            )

    def _spread_memes(self, tick: int, log: EventLog) -> None:
        infected = [a for a in self.alive_agents() if a.infected_meme]
        clean = [a for a in self.alive_agents() if not a.infected_meme]
        for src in infected:
            for dst in clean:
                if math.hypot(src.x - dst.x, src.y - dst.y) <= config.MEME_INFECTION_RADIUS:
                    if dst.apply_meme(src.infected_meme, src.goal, tick):
                        log.add(
                            tick,
                            "meme",
                            f"{src.agent_id} → {dst.agent_id}: мем «{src.infected_meme}»",
                            self.name,
                        )

    def _divine_event(self, tick: int, rng: np.random.Generator, log: EventLog, reason: str) -> None:
        alive = self.alive_agents()
        if not alive:
            return
        chosen = alive[int(rng.integers(0, len(alive)))]
        chosen.energy = min(config.AGENT_MAX_ENERGY, chosen.energy + 22)
        # Скачок «интеллекта»: расширяем память мета-событием и чуть сдвигаем геном к удивлению.
        chosen.remember(tick, "divine", reason)
        chosen.genome["surprise"] = chosen.genome.get("surprise", 0.2) + 0.12
        total = sum(chosen.genome.values())
        chosen.genome = {k: v / total for k, v in chosen.genome.items()}
        art = Artifact(
            artifact_id=_sid("D"),
            x=chosen.x,
            y=chosen.y,
            kind="relic",
            power=1.0,
            created_tick=tick,
            author_id=chosen.agent_id,
            ttl=120,
        )
        self.artifacts.append(art)
        log.add(
            tick,
            "divine",
            f"{chosen.agent_id} получил реликвию и скачок удивления ({reason})",
            self.name,
        )

    def _sip_environment(self, agent: Agent) -> None:
        """Приток от скважины, артефактов, туш и соседства соплеменников."""
        for spring in self.springs:
            if math.hypot(spring.x - agent.x, spring.y - agent.y) <= config.SPRING_RADIUS:
                agent.energy = min(
                    config.AGENT_MAX_ENERGY,
                    agent.energy + config.SPRING_SIP * spring.power,
                )
                break
        for art in self.artifacts:
            if math.hypot(art.x - agent.x, art.y - agent.y) <= config.ARTIFACT_SIP_RADIUS:
                scale = 1.25 if art.kind == "well" else 1.0
                if art.kind == "relic":
                    scale = 1.45
                agent.energy = min(
                    config.AGENT_MAX_ENERGY,
                    agent.energy + config.ARTIFACT_SIP * art.power * scale,
                )
                break
        for body in self.carcasses:
            if body.energy <= 0.05:
                continue
            if math.hypot(body.x - agent.x, body.y - agent.y) <= config.CARCASS_RADIUS:
                take = min(config.CARCASS_SIP, body.energy)
                body.energy -= take
                agent.energy = min(config.AGENT_MAX_ENERGY, agent.energy + take)
                break
        if agent.tribe_id:
            kin = 0
            for other in self.alive_agents():
                if other.agent_id == agent.agent_id or other.tribe_id != agent.tribe_id:
                    continue
                if math.hypot(other.x - agent.x, other.y - agent.y) <= config.BOND_DISTANCE:
                    kin += 1
            if kin >= 2:
                agent.energy = min(config.AGENT_MAX_ENERGY, agent.energy + config.TRIBE_HUDDLE_BONUS)

    def _tick_relics(self) -> None:
        remain = []
        for relic in self.relics:
            relic.ttl -= 1
            if relic.ttl <= 0:
                continue
            for agent in self.alive_agents():
                if math.hypot(agent.x - relic.x, agent.y - relic.y) <= config.CULTURE_RELIC_RADIUS:
                    agent.culture.absorb(relic.culture, config.CULTURE_RELIC_ABSORB)
            remain.append(relic)
        self.relics = remain

    def _age_carcasses(self) -> None:
        remain = []
        for body in self.carcasses:
            body.ttl -= 1
            if body.ttl > 0 and body.energy > 0.05:
                remain.append(body)
        self.carcasses = remain[: config.MAX_CARCASSES_PER_BUBBLE]

    def _kill(self, agent: Agent, tick: int, log: EventLog, reason: str) -> None:
        if not agent.alive:
            return
        released = config.CARCASS_ENERGY
        agent.alive = False
        agent.energy = 0.0
        agent.death_reason = reason
        agent.remember(tick, "death", reason)
        self.deaths += 1
        self.death_causes[reason] = self.death_causes.get(reason, 0) + 1
        self.death_log.append(
            DeathRecord(
                tick=tick,
                agent_id=agent.agent_id,
                reason=reason,
                goal=agent.goal,
                tribe_id=agent.tribe_id,
                energy_released=released,
            )
        )
        if len(self.carcasses) < config.MAX_CARCASSES_PER_BUBBLE:
            self.carcasses.append(
                Carcass(
                    carcass_id=_sid("K"),
                    x=agent.x,
                    y=agent.y,
                    energy=released,
                    ttl=config.CARCASS_TTL,
                    cause=reason,
                    agent_id=agent.agent_id,
                )
            )
        tribe_bit = f", племя {agent.tribe_id}" if agent.tribe_id else ""
        log.add(
            tick,
            "death",
            f"{agent.agent_id} погиб ({reason}, цель {config.GOAL_RU.get(agent.goal, agent.goal)}{tribe_bit}, +{released:.0f}E в среду)",
            self.name,
        )

    def receive_traveler(self, agent: Agent, tick: int, rng: np.random.Generator) -> None:
        agent.bubble_id = self.bubble_id
        agent.traveled_wormhole = True
        ang = float(rng.uniform(0, 2 * math.pi))
        rad = float(rng.uniform(0.2, 0.55) * self.physics.radius)
        agent.x = math.cos(ang) * rad
        agent.y = math.sin(ang) * rad
        agent.vx *= 0.4
        agent.vy *= 0.4
        agent.energy *= 0.75
        agent.remember(tick, "wormhole", f"прибыл в {self.name}")
        if agent not in self.agents:
            self.agents.append(agent)

    def stats(self) -> dict:
        alive = self.alive_agents()
        goals = {g: 0 for g in config.GOALS}
        for a in alive:
            goals[a.goal] = goals.get(a.goal, 0) + 1
        return {
            "name": self.name,
            "alive": len(alive),
            "dead": self.deaths,
            "births": self.births,
            "energy": float(sum(a.energy for a in alive)),
            "avg_energy": float(np.mean([a.energy for a in alive])) if alive else 0.0,
            "tribes": len(self.social.tribes()),
            "civs": len(self.social.civilizations()),
            "artifacts": len(self.artifacts),
            "particles": len(self.particles),
            "radius": self.physics.radius,
            "g": self.physics.effective_g(),
            "c": self.physics.effective_c(),
            "entropy": self.physics.effective_entropy(),
            "goals": goals,
            "collapsed": self.collapsed,
            "generation_max": max((a.generation for a in alive), default=0),
            "min_energy": float(min((a.energy for a in alive), default=0.0)),
            "weather": self.field.dominant(),
            "weather_i": self.field.intensity,
            "weather_label": self.field.source_label,
            "weather_divine": self.field.divine,
            "carcasses": len(self.carcasses),
            "relics": len(self.relics),
            "carcass_energy": float(sum(c.energy for c in self.carcasses)),
            "death_causes": dict(self.death_causes),
        }

    def to_dict(self) -> dict:
        return {
            "bubble_id": self.bubble_id,
            "name": self.name,
            "flavor": self.flavor,
            "physics": self.physics.to_dict(),
            "agents": [a.to_dict() for a in self.agents],
            "particles": [p.to_dict() for p in self.particles],
            "artifacts": [a.to_dict() for a in self.artifacts],
            "carcasses": [c.to_dict() for c in self.carcasses],
            "relics": [r.to_dict() for r in self.relics],
            "springs": [s.to_dict() for s in self.springs],
            "social": self.social.to_dict(),
            "field": self.field.to_dict(),
            "collapsed": self.collapsed,
            "deaths": self.deaths,
            "births": self.births,
            "pin_ttl": self.pin_ttl,
            "death_causes": dict(self.death_causes),
            "death_log": [d.to_dict() for d in self.death_log],
        }

    @classmethod
    def from_dict(cls, data: dict, rng: np.random.Generator) -> "Bubble":
        bubble = cls.__new__(cls)
        bubble.bubble_id = data["bubble_id"]
        bubble.name = data["name"]
        bubble.flavor = dict(data.get("flavor", {}))
        bubble.physics = PhysicsState.from_dict(data["physics"])
        bubble.agents = [Agent.from_dict(a) for a in data.get("agents", [])]
        bubble.particles = [Particle.from_dict(p) for p in data.get("particles", [])]
        bubble.artifacts = [Artifact.from_dict(a) for a in data.get("artifacts", [])]
        bubble.carcasses = [Carcass.from_dict(c) for c in data.get("carcasses", [])]
        bubble.relics = [Relic.from_dict(r) for r in data.get("relics", [])]
        bubble.springs = [Spring.from_dict(s) for s in data.get("springs", [])]
        if not bubble.springs:
            bubble.springs = [Spring(x=0.0, y=0.0, power=config.SPRING_POWER)]
        bubble.social = SocialGraph.from_dict(data.get("social", {}))
        bubble.field = EmotionField.from_dict(data.get("field", {}))
        bubble.collapsed = data.get("collapsed", False)
        bubble.deaths = data.get("deaths", 0)
        bubble.births = data.get("births", 0)
        bubble.pin_ttl = data.get("pin_ttl", 0)
        bubble.death_causes = dict(data.get("death_causes") or {k: 0 for k in config.DEATH_REASONS})
        bubble.death_log = [DeathRecord.from_dict(d) for d in data.get("death_log", [])]
        return bubble


class Multiverse:
    def __init__(self, seed: int = config.DEFAULT_SEED, real_x: bool = False):
        self.seed = seed
        self.rng = np.random.default_rng(seed)
        self.tick = 0
        self.time_scale = 1  # 0 = пауза, 1/2/5/10 = ускорение (в интерактиве)
        self.frozen = False
        self.x_source: XDataSource = make_x_source(self.rng, real=real_x)
        self.bubbles: List[Bubble] = [Bubble(i, self.rng) for i in range(config.NUM_BUBBLES)]
        self.wormholes: List[Wormhole] = []
        self.log = EventLog()
        self.detector = EmergentDetector()
        self.last_field = EmotionField()
        self.last_pack: Dict[int, EmotionField] = {}
        self.story = StoryReel()
        self.real_x = bool(real_x)
        channel = type(self.x_source).__name__
        self.log.add(
            0,
            "boot",
            f"мультивселенная зажглась, seed={seed}, пузырей={config.NUM_BUBBLES}, X={channel}",
        )
        self._ingest_x(initial=True)

    def active_wormholes(self) -> List[Wormhole]:
        return [w for w in self.wormholes if w.ttl > 0]

    def step(self) -> None:
        if self.frozen:
            return
        self.tick += 1

        if self.tick % config.TICKS_PER_X_UPDATE == 0:
            self._ingest_x()

        # Червоточины стареют.
        for wh in self.wormholes:
            wh.ttl -= 1
        closing = [w for w in self.wormholes if w.ttl == 0]
        for wh in closing:
            self.log.add(
                self.tick,
                "wormhole",
                f"туннель {self.bubbles[wh.a].name} ⇄ {self.bubbles[wh.b].name} закрылся",
            )
        self.wormholes = [w for w in self.wormholes if w.ttl > 0]

        pending: List[Tuple[Agent, Wormhole, int]] = []
        for bubble in self.bubbles:
            transfers = bubble.tick(self.tick, self.rng, self.wormholes, self.log)
            for agent, wh in transfers:
                pending.append((agent, wh, bubble.bubble_id))

        for agent, wh, src in pending:
            dst_id = wh.other(src)
            src_bubble = self.bubbles[src]
            dst_bubble = self.bubbles[dst_id]
            if agent in src_bubble.agents:
                src_bubble.agents.remove(agent)
            dst_bubble.receive_traveler(agent, self.tick, self.rng)
            self.log.add(
                self.tick,
                "wormhole",
                f"{agent.agent_id} прошёл {src_bubble.name} → {dst_bubble.name}",
                src_bubble.name,
                emergent=True,
            )
            self.story.add(
                self.tick,
                f"{agent.agent_id} проваливается из {src_bubble.name} в {dst_bubble.name} сквозь червоточину.",
                "wormhole",
            )

        for rec in self.detector.observe(self):
            self.log.add(self.tick, "phenomenon", rec.detail, emergent=True)
            line = narrate_event("phenomenon", rec.detail, None)
            if line:
                self.story.add(self.tick, line, "phenomenon")

    def run(self, n: int) -> None:
        for _ in range(n):
            if self.frozen:
                break
            self.step()

    def _ingest_x(self, initial: bool = False) -> None:
        pack = fetch_weather_pack(self.x_source, self.tick)
        if not config.LOCAL_X_WEATHER:
            # Один фон на всех — прежний режим.
            shared = pack.get(0) or EmotionField()
            pack = {i: EmotionField.from_dict(shared.to_dict()) for i in range(config.NUM_BUBBLES)}
        self.last_pack = pack
        fields = [pack[i] for i in range(config.NUM_BUBBLES) if i in pack]
        self.last_field = average_fields(fields, label="ensemble" if config.LOCAL_X_WEATHER else fields[0].source_label)
        label = "старт" if initial else "обновление X"
        if config.LOCAL_X_WEATHER:
            mosaic = ", ".join(
                f"{b.name}={config.EMOTION_RU[pack[b.bubble_id].dominant()]}:{pack[b.bubble_id].intensity:.2f}"
                for b in self.bubbles if b.bubble_id in pack
            )
            self.log.add(
                self.tick,
                "x",
                f"{label}: локальные ленты | разброс={weather_divergence(fields):.2f} | {mosaic}",
            )
            self.story.ingest_pack(self.tick, pack)
        else:
            field = self.last_field
            self.log.add(
                self.tick,
                "x",
                f"{label}: {field.source_label} | "
                f"доминанта {config.EMOTION_RU[field.dominant()]} "
                f"I={field.intensity:.2f} | тренды: {', '.join(field.trending[:3])}",
            )

        for bubble in self.bubbles:
            local = pack.get(bubble.bubble_id)
            if local is None:
                continue
            bubble.ingest_field(local, self.tick, self.rng, self.log)
            if config.LOCAL_X_WEATHER and local.is_burst() and self.rng.random() < 0.32:
                if local.dominant() == "anger":
                    bubble.physics.g *= 1.12
                    note = "локальный скачок G"
                elif local.dominant() == "joy":
                    bubble.physics.radius = min(config.MAX_RADIUS, bubble.physics.radius * 1.06)
                    note = "локальный скачок радиуса"
                elif local.dominant() == "fear":
                    bubble.physics.dark_energy += 0.08
                    note = "локальный всплеск тёмной энергии"
                else:
                    bubble.physics.c *= 1.08
                    note = "локальный скачок c"
                self.log.add(self.tick, "constant", note, bubble.name)

        self._maybe_storm_tunnels(pack)

    def _maybe_storm_tunnels(self, pack: Dict[int, EmotionField]) -> None:
        """Туннель: сильный локальный всплеск, при локальных лентах — ещё и градиент погоды."""
        if config.LOCAL_X_WEATHER:
            best = None
            best_score = 0.0
            ids = [b.bubble_id for b in self.bubbles if not b.collapsed]
            for i, a in enumerate(ids):
                for b in ids[i + 1 :]:
                    fa, fb = pack.get(a), pack.get(b)
                    if fa is None or fb is None:
                        continue
                    if max(fa.intensity, fb.intensity) < config.WORMHOLE_MIN_INTENSITY:
                        continue
                    score = fa.intensity * fb.intensity * (0.35 + fa.distance(fb))
                    if score > best_score:
                        best_score = score
                        best = (a, b, fa, fb)
            if best is None:
                return
            a, b, fa, fb = best
            reason = (
                f"градиент {self.bubbles[a].name}:{config.EMOTION_RU[fa.dominant()]} "
                f"⇄ {self.bubbles[b].name}:{config.EMOTION_RU[fb.dominant()]}"
            )
            self.maybe_open_wormhole(max(fa.intensity, fb.intensity), reason=reason, a=a, b=b)
            return

        field = self.last_field
        if field.intensity >= config.WORMHOLE_MIN_INTENSITY:
            self.maybe_open_wormhole(field.intensity, reason="эмоциональный сверхвсплеск")
        if field.is_burst() and self.rng.random() < 0.45:
            target = self.bubbles[int(self.rng.integers(0, len(self.bubbles)))]
            if field.dominant() == "anger":
                target.physics.g *= 1.15
                note = "константа G скачкообразно выросла"
            elif field.dominant() == "joy":
                target.physics.radius = min(config.MAX_RADIUS, target.physics.radius * 1.08)
                note = "радиус пузыря скачкообразно вырос"
            else:
                target.physics.c *= 1.10
                note = "потолок скорости временно поднят"
            self.log.add(self.tick, "constant", note, target.name)

    def maybe_open_wormhole(self, intensity: float, reason: str = "", a: Optional[int] = None, b: Optional[int] = None) -> Optional[Wormhole]:
        if len(self.active_wormholes()) >= config.MAX_ACTIVE_WORMHOLES:
            return None
        if a is None or b is None:
            pair = self.rng.choice(config.NUM_BUBBLES, size=2, replace=False)
            a, b = int(pair[0]), int(pair[1])
        if a == b:
            return None
        ba, bb = self.bubbles[a], self.bubbles[b]
        if ba.collapsed or bb.collapsed:
            return None
        ang_a = float(self.rng.uniform(0, 2 * math.pi))
        ang_b = float(self.rng.uniform(0, 2 * math.pi))
        ra = ba.physics.radius * 0.55
        rb = bb.physics.radius * 0.55
        wh = Wormhole(
            wormhole_id=_sid("W"),
            a=a,
            b=b,
            ax=math.cos(ang_a) * ra,
            ay=math.sin(ang_a) * ra,
            bx=math.cos(ang_b) * rb,
            by=math.sin(ang_b) * rb,
            ttl=config.WORMHOLE_DURATION,
            intensity=intensity,
            opened_tick=self.tick,
        )
        self.wormholes.append(wh)
        self.log.add(
            self.tick,
            "wormhole",
            f"открыт туннель {ba.name} ⇄ {bb.name} ({reason or 'всплеск'})",
            emergent=True,
        )
        return wh

    def inject_post(
        self,
        text: str,
        bubble_ids: Optional[List[int]] = None,
        force: float = 1.25,
        author: str = "operator",
    ) -> str:
        from x_data import classify_posts

        field = classify_posts([{"text": text, "author": author, "likes": 500, "reposts": 80}], "inject")
        field.intensity = float(min(1.0, field.intensity * force))
        targets = bubble_ids if bubble_ids is not None else [self._target_default()]
        for bid in targets:
            if 0 <= bid < len(self.bubbles):
                self.bubbles[bid].pin_ttl = 0
                self.bubbles[bid].ingest_field(field, self.tick, self.rng, self.log)
        names = ", ".join(self.bubbles[i].name for i in targets if 0 <= i < 7)
        line = (
            f"Оператор вбрасывает пост @{author} в {names}: "
            f"«{text[:70]}» → {config.EMOTION_RU[field.dominant()]} I={field.intensity:.2f}"
        )
        self.story.add(self.tick, line, "inject")
        self.log.add(self.tick, "inject", line)
        return line

    def pin_emotion(self, bubble_id: int, ticks: int = 20) -> str:
        bubble = self.bubbles[bubble_id]
        bubble.pin_ttl = max(1, ticks)
        line = f"{bubble.name}: эмоция «{config.EMOTION_RU[bubble.field.dominant()]}» закреплена на {ticks} тиков"
        self.story.add(self.tick, line, "pin")
        self.log.add(self.tick, "pin", line, bubble.name)
        return line

    def amplify_current(self, emotion: Optional[str] = None, factor: float = 2.0) -> str:
        touched = []
        for bubble in self.bubbles:
            if bubble.collapsed:
                continue
            raw = bubble.field.as_dict()
            key = emotion or bubble.field.dominant()
            if key not in raw:
                continue
            raw[key] *= factor
            from emotions import normalize_components

            comp = normalize_components(raw)
            for name, val in comp.items():
                setattr(bubble.field, name, val)
            bubble.field.intensity = min(1.0, bubble.field.intensity * (1.0 + 0.35 * factor))
            bubble.ingest_field(bubble.field, self.tick, self.rng, self.log)
            touched.append(f"{bubble.name}:{config.EMOTION_RU[key]}")
        line = f"Усиление ×{factor:.1f}: " + ", ".join(touched)
        self.story.add(self.tick, line, "amp")
        return line

    def clear_influence(self, bubble_id: Optional[int] = None) -> str:
        calm = EmotionField(joy=0.2, fear=0.2, anger=0.2, surprise=0.2, disgust=0.2, intensity=0.25, source_label="очищено")
        ids = [bubble_id] if bubble_id is not None else list(range(config.NUM_BUBBLES))
        for bid in ids:
            self.bubbles[bid].pin_ttl = 0
            self.bubbles[bid].ingest_field(calm, self.tick, self.rng, self.log)
        line = "Влияние X сброшено" + (f" в {self.bubbles[bubble_id].name}" if bubble_id is not None else " во всех пузырях")
        self.story.add(self.tick, line, "clear")
        return line

    def sync_all(self, emotion: Optional[str] = None) -> str:
        emo = emotion or self.last_field.dominant()
        raw = {name: 0.06 for name in config.EMOTIONS}
        raw[emo] = 0.76
        field = EmotionField(
            joy=raw["joy"], fear=raw["fear"], anger=raw["anger"],
            surprise=raw["surprise"], disgust=raw["disgust"],
            intensity=0.88, source_label=f"sync:{emo}",
            posts=list(self.last_field.posts[:3]),
        )
        for bubble in self.bubbles:
            bubble.pin_ttl = 0
            bubble.ingest_field(field, self.tick, self.rng, self.log)
        line = f"Все пузыри синхронизированы под «{config.EMOTION_RU[emo]}»"
        self.story.add(self.tick, line, "sync")
        return line

    def _target_default(self) -> int:
        return int(self.rng.integers(0, config.NUM_BUBBLES))

    def create_event(self, kind: str, bubble_id: Optional[int] = None) -> str:
        """Ручное вмешательство пользователя."""
        target = self.bubbles[bubble_id] if bubble_id is not None else self.bubbles[int(self.rng.integers(0, 7))]
        kind = kind.lower().strip()
        if kind in {"joy", "радость"}:
            field = EmotionField(joy=0.7, fear=0.07, anger=0.07, surprise=0.1, disgust=0.06, intensity=0.9, source_label="ручная радость")
            target.ingest_field(field, self.tick, self.rng, self.log)
            return f"{target.name}: навязана радость"
        if kind in {"fear", "страх"}:
            field = EmotionField(joy=0.05, fear=0.7, anger=0.1, surprise=0.08, disgust=0.07, intensity=0.9, source_label="ручной страх")
            target.ingest_field(field, self.tick, self.rng, self.log)
            return f"{target.name}: навязан страх"
        if kind in {"anger", "гнев"}:
            field = EmotionField(joy=0.05, fear=0.1, anger=0.7, surprise=0.08, disgust=0.07, intensity=0.92, source_label="ручной гнев")
            target.ingest_field(field, self.tick, self.rng, self.log)
            return f"{target.name}: навязан гнев"
        if kind in {"surprise", "удивление"}:
            field = EmotionField(joy=0.1, fear=0.08, anger=0.08, surprise=0.66, disgust=0.08, intensity=0.9, source_label="ручное удивление")
            target.ingest_field(field, self.tick, self.rng, self.log)
            return f"{target.name}: навязано удивление"
        if kind in {"disgust", "отвращение"}:
            field = EmotionField(joy=0.06, fear=0.1, anger=0.12, surprise=0.08, disgust=0.64, intensity=0.9, source_label="ручное отвращение")
            target.ingest_field(field, self.tick, self.rng, self.log)
            return f"{target.name}: навязано отвращение"
        if kind in {"divine", "бог", "grok"}:
            field = EmotionField(joy=0.2, fear=0.1, anger=0.08, surprise=0.5, disgust=0.12, intensity=0.95, source_label="ручной Grok", divine=True, divine_reason="прямое вмешательство оператора")
            target.ingest_field(field, self.tick, self.rng, self.log)
            return f"{target.name}: божественное событие"
        if kind in {"meme", "мем"}:
            target._seed_meme(self.tick, {"name": "operator_signal", "goal": "exploration"}, self.rng, self.log)
            return f"{target.name}: посеян операторский мем"
        return f"неизвестный тип события: {kind}"

    def summary(self) -> dict:
        causes: Dict[str, int] = {k: 0 for k in config.DEATH_REASONS}
        for bubble in self.bubbles:
            for reason, n in bubble.death_causes.items():
                causes[reason] = causes.get(reason, 0) + n
        alive_e = [a.energy for b in self.bubbles for a in b.alive_agents()]
        return {
            "tick": self.tick,
            "hours": self.tick,
            "alive": sum(len(b.alive_agents()) for b in self.bubbles),
            "deaths": sum(b.deaths for b in self.bubbles),
            "births": sum(b.births for b in self.bubbles),
            "tribes": sum(len(b.social.tribes()) for b in self.bubbles),
            "civs": sum(len(b.social.civilizations()) for b in self.bubbles),
            "wormholes": len(self.active_wormholes()),
            "phenomena": len(self.detector.seen),
            "collapsed": sum(1 for b in self.bubbles if b.collapsed),
            "avg_energy": float(np.mean(alive_e)) if alive_e else 0.0,
            "min_energy": float(min(alive_e)) if alive_e else 0.0,
            "carcasses": sum(len(b.carcasses) for b in self.bubbles),
            "death_causes": causes,
            "field": self.last_field.to_dict(),
            "bubbles": [b.stats() for b in self.bubbles],
            "real_x": getattr(self, "real_x", False),
            "x_channel": getattr(self.x_source, "last_channel", type(self.x_source).__name__),
            "x_history": list(getattr(self.x_source, "history", [])),
            "local_weather": bool(config.LOCAL_X_WEATHER),
            "weather_divergence": weather_divergence(
                [b.field for b in self.bubbles]
            ),
            "weather_mosaic": {
                b.name: {"dom": b.field.dominant(), "I": b.field.intensity}
                for b in self.bubbles
            },
        }

    def to_dict(self) -> dict:
        return {
            "seed": self.seed,
            "tick": self.tick,
            "time_scale": self.time_scale,
            "frozen": self.frozen,
            "bubbles": [b.to_dict() for b in self.bubbles],
            "wormholes": [w.to_dict() for w in self.wormholes],
            "log": self.log.to_dict(),
            "detector": self.detector.to_dict(),
            "last_field": self.last_field.to_dict(),
            "last_pack": {str(k): v.to_dict() for k, v in getattr(self, "last_pack", {}).items()},
            "real_x": getattr(self, "real_x", False),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Multiverse":
        mv = cls.__new__(cls)
        mv.seed = data.get("seed", config.DEFAULT_SEED)
        mv.rng = np.random.default_rng(mv.seed + data.get("tick", 0))
        mv.tick = data.get("tick", 0)
        mv.time_scale = data.get("time_scale", 1)
        mv.frozen = data.get("frozen", False)
        mv.real_x = data.get("real_x", False)
        mv.x_source = make_x_source(mv.rng, real=mv.real_x)
        mv.bubbles = [Bubble.from_dict(b, mv.rng) for b in data.get("bubbles", [])]
        mv.wormholes = [Wormhole.from_dict(w) for w in data.get("wormholes", [])]
        mv.log = EventLog.from_dict(data.get("log", {}))
        mv.detector = EmergentDetector.from_dict(data.get("detector", {}))
        mv.last_field = EmotionField.from_dict(data.get("last_field", {}))
        mv.last_pack = {
            int(k): EmotionField.from_dict(v) for k, v in data.get("last_pack", {}).items()
        }
        mv.story = StoryReel()
        return mv
