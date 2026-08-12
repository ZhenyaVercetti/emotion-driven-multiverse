"""
Журнал событий и детектор emergent-феноменов.

Феномен считается emergent, если он НЕ прописан как готовый скрипт
(нет «запусти войну», «построй цивилизацию»), а собран детектором
из устойчивых структур, которые сложились сами.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set

import config


@dataclass
class Event:
    tick: int
    kind: str
    bubble: Optional[str]
    text: str
    emergent: bool = False

    def to_dict(self) -> dict:
        return {
            "tick": self.tick,
            "kind": self.kind,
            "bubble": self.bubble,
            "text": self.text,
            "emergent": self.emergent,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Event":
        return cls(**data)

    def render(self) -> str:
        flag = "✦" if self.emergent else "·"
        where = f"[{self.bubble}] " if self.bubble else ""
        return f"t={self.tick:04d} {flag} {self.kind:16s} {where}{self.text}"


class EventLog:
    def __init__(self) -> None:
        self.events: List[Event] = []

    def add(
        self,
        tick: int,
        kind: str,
        text: str,
        bubble: Optional[str] = None,
        emergent: bool = False,
    ) -> Event:
        event = Event(tick, kind, bubble, text, emergent)
        self.events.append(event)
        if kind in {"civilization", "wormhole", "collapse", "phenomenon", "divine", "shatter"}:
            self._persist_key_moment(event)
        return event

    def recent(self, n: int = 12) -> List[Event]:
        return self.events[-n:]

    def emergent(self) -> List[Event]:
        return [e for e in self.events if e.emergent]

    def to_dict(self) -> dict:
        return {"events": [e.to_dict() for e in self.events]}

    @classmethod
    def from_dict(cls, data: dict) -> "EventLog":
        log = cls()
        log.events = [Event.from_dict(item) for item in data.get("events", [])]
        return log

    @staticmethod
    def _persist_key_moment(event: Event) -> None:
        os.makedirs(config.EVENTS_DIR, exist_ok=True)
        name = f"t{event.tick:04d}_{event.kind}.txt"
        path = os.path.join(config.EVENTS_DIR, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(event.render() + "\n")


@dataclass
class PhenomenonRecord:
    name: str
    first_tick: int
    last_tick: int
    count: int
    detail: str
    novel: bool = True

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "first_tick": self.first_tick,
            "last_tick": self.last_tick,
            "count": self.count,
            "detail": self.detail,
            "novel": self.novel,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "PhenomenonRecord":
        return cls(**data)


class EmergentDetector:
    """
    Ищет структуры, которых нет в коде как готовых механик.

    Каждый детектор — наблюдение над состоянием, а не команда агентам.
    """

    def __init__(self) -> None:
        self.seen: Dict[str, PhenomenonRecord] = {}
        self._goal_lock_streak: Dict[int, int] = {}
        self._sync_streak: Dict[int, int] = {}
        self._echo_keys: Set[str] = set()

    def observe(self, multiverse) -> List[PhenomenonRecord]:
        found: List[PhenomenonRecord] = []
        found.extend(self._parallel_tribes(multiverse))
        found.extend(self._goal_cascade(multiverse))
        found.extend(self._wormhole_diaspora(multiverse))
        found.extend(self._entropy_well(multiverse))
        found.extend(self._velocity_lock(multiverse))
        found.extend(self._hybrid_generation(multiverse))
        found.extend(self._dark_spiral(multiverse))
        found.extend(self._cross_bubble_echo(multiverse))
        found.extend(self._artifact_lattice(multiverse))
        found.extend(self._meme_speciation(multiverse))
        found.extend(self._famine(multiverse))
        found.extend(self._hunt_cull(multiverse))
        found.extend(self._necropolis(multiverse))
        found.extend(self._goal_extinction(multiverse))
        found.extend(self._scavenger_ring(multiverse))
        found.extend(self._selection_lock(multiverse))
        found.extend(self._weather_mosaic(multiverse))
        found.extend(self._weather_strategy_lock(multiverse))
        found.extend(self._culture_lineage(multiverse))
        return found

    def _remember(self, name: str, tick: int, detail: str) -> Optional[PhenomenonRecord]:
        if name in self.seen:
            rec = self.seen[name]
            rec.last_tick = tick
            rec.count += 1
            rec.detail = detail
            return None  # уже знаем — не спамим
        rec = PhenomenonRecord(name, tick, tick, 1, detail, novel=True)
        self.seen[name] = rec
        return rec

    def _parallel_tribes(self, mv) -> List[PhenomenonRecord]:
        """Одинаковые цели доминируют в двух изолированных пузырях."""
        leaders = []
        for bubble in mv.bubbles:
            alive = bubble.alive_agents()
            if len(alive) < 3:
                continue
            goals = {}
            for agent in alive:
                goals[agent.goal] = goals.get(agent.goal, 0) + 1
            goal, count = max(goals.items(), key=lambda kv: kv[1])
            if count / len(alive) >= 0.7:
                leaders.append((bubble.name, goal, count, len(alive)))
        out = []
        by_goal: Dict[str, list] = {}
        for item in leaders:
            by_goal.setdefault(item[1], []).append(item)
        for goal, items in by_goal.items():
            if len(items) >= 2 and not mv.active_wormholes():
                names = ", ".join(i[0] for i in items)
                named = {i[0]: None for i in items}
                for bubble in mv.bubbles:
                    if bubble.name in named:
                        named[bubble.name] = bubble.field.dominant()
                weathers = [w for w in named.values() if w]
                extra = ""
                if config.LOCAL_X_WEATHER and len(set(weathers)) > 1:
                    extra = " при РАЗНОЙ локальной погоде " + ", ".join(
                        f"{name}={config.EMOTION_RU[dom]}" for name, dom in named.items() if dom
                    )
                rec = self._remember(
                    f"parallel:{goal}",
                    mv.tick,
                    f"Изолированные пузыри {names} независимо сошлись к цели «{config.GOAL_RU[goal]}»{extra}",
                )
                if rec:
                    out.append(rec)
        return out

    def _goal_cascade(self, mv) -> List[PhenomenonRecord]:
        out = []
        for bubble in mv.bubbles:
            alive = bubble.alive_agents()
            if len(alive) < 4:
                self._goal_lock_streak[bubble.bubble_id] = 0
                continue
            goals = {agent.goal for agent in alive}
            if len(goals) == 1:
                self._goal_lock_streak[bubble.bubble_id] = self._goal_lock_streak.get(bubble.bubble_id, 0) + 1
            else:
                self._goal_lock_streak[bubble.bubble_id] = 0
            if self._goal_lock_streak.get(bubble.bubble_id, 0) == 8:
                goal = next(iter(goals))
                rec = self._remember(
                    f"cascade:{bubble.bubble_id}:{goal}",
                    mv.tick,
                    f"{bubble.name}: все живые агенты 8 тиков держат одну цель «{config.GOAL_RU[goal]}»",
                )
                if rec:
                    out.append(rec)
        return out

    def _wormhole_diaspora(self, mv) -> List[PhenomenonRecord]:
        out = []
        for bubble in mv.bubbles:
            migrants = [
                a for a in bubble.alive_agents()
                if a.origin_bubble != bubble.bubble_id and a.traveled_wormhole
            ]
            natives = [a for a in bubble.alive_agents() if a.origin_bubble == bubble.bubble_id]
            if migrants and natives and any(m.generation >= 1 for m in migrants):
                rec = self._remember(
                    f"diaspora:{bubble.bubble_id}",
                    mv.tick,
                    f"{bubble.name}: пришелец из другого пузыря дал потомство "
                    f"({len(migrants)} мигрантов / {len(natives)} местных)",
                )
                if rec:
                    out.append(rec)
            elif len(migrants) >= 2:
                rec = self._remember(
                    f"colony:{bubble.bubble_id}",
                    mv.tick,
                    f"{bubble.name}: сразу несколько агентов-пришельцев удерживают плацдарм",
                )
                if rec:
                    out.append(rec)
        return out

    def _entropy_well(self, mv) -> List[PhenomenonRecord]:
        out = []
        for bubble in mv.bubbles:
            if len(bubble.artifacts) < 2:
                continue
            creatives = [a for a in bubble.alive_agents() if a.goal == "creativity"]
            baseline = config.BASE_ENTROPY * bubble.flavor.get("entropy", 1.0)
            drop = baseline - bubble.physics.entropy
            if len(creatives) >= 2 and drop >= 0.035:
                rec = self._remember(
                    f"well:{bubble.bubble_id}",
                    mv.tick,
                    f"{bubble.name}: творцы и {len(bubble.artifacts)} артефактов "
                    f"опустили энтропию на {drop:.3f} от якоря пузыря",
                )
                if rec:
                    out.append(rec)
        return out

    def _velocity_lock(self, mv) -> List[PhenomenonRecord]:
        import math

        out = []
        for bubble in mv.bubbles:
            alive = bubble.alive_agents()
            if len(alive) < 4:
                self._sync_streak[bubble.bubble_id] = 0
                continue
            angles = [math.atan2(a.vy, a.vx) for a in alive if abs(a.vx) + abs(a.vy) > 0.05]
            if len(angles) < 4:
                self._sync_streak[bubble.bubble_id] = 0
                continue
            # Круговая дисперсия: если все летят почти в одну сторону.
            import numpy as np

            mean = np.arctan2(np.mean(np.sin(angles)), np.mean(np.cos(angles)))
            spread = np.mean([abs(_angle_diff(a, mean)) for a in angles])
            if spread < 0.45:
                self._sync_streak[bubble.bubble_id] = self._sync_streak.get(bubble.bubble_id, 0) + 1
            else:
                self._sync_streak[bubble.bubble_id] = 0
            if self._sync_streak.get(bubble.bubble_id, 0) == 6:
                rec = self._remember(
                    f"sync:{bubble.bubble_id}",
                    mv.tick,
                    f"{bubble.name}: стая синхронизировала направление полёта на 6 тиков",
                )
                if rec:
                    out.append(rec)
        return out

    def _hybrid_generation(self, mv) -> List[PhenomenonRecord]:
        out = []
        for bubble in mv.bubbles:
            seniors = [a for a in bubble.alive_agents() if a.generation >= 3]
            if seniors:
                rec = self._remember(
                    f"gen3:{bubble.bubble_id}",
                    mv.tick,
                    f"{bubble.name}: появилось поколение {max(a.generation for a in seniors)} "
                    f"— геном уже далёк от стартового",
                )
                if rec:
                    out.append(rec)
        return out

    def _dark_spiral(self, mv) -> List[PhenomenonRecord]:
        import math

        out = []
        for bubble in mv.bubbles:
            if bubble.physics.dark_energy < 0.12:
                continue
            alive = bubble.alive_agents()
            if len(alive) < 4:
                continue
            inward = 0
            for agent in alive:
                r = math.hypot(agent.x, agent.y) + 1e-6
                radial_v = (agent.vx * agent.x + agent.vy * agent.y) / r
                if radial_v < -0.05:
                    inward += 1
            if inward >= max(3, int(0.7 * len(alive))):
                rec = self._remember(
                    f"spiral:{bubble.bubble_id}",
                    mv.tick,
                    f"{bubble.name}: страх собрал тёмную спираль "
                    f"({inward}/{len(alive)} агентов падают к центру)",
                )
                if rec:
                    out.append(rec)
        return out

    def _cross_bubble_echo(self, mv) -> List[PhenomenonRecord]:
        """
        Параллельная эволюция без туннеля: в двух пузырях одновременно
        родились племена близкого размера и с похожим доминирующим геномом.
        """
        out = []
        portraits = []
        for bubble in mv.bubbles:
            tribes = bubble.social.tribes()
            if not tribes:
                continue
            alive = bubble.alive_agents()
            if not alive:
                continue
            avg = {e: 0.0 for e in config.EMOTIONS}
            for agent in alive:
                for e, v in agent.genome.items():
                    avg[e] += v
            n = len(alive)
            avg = {k: v / n for k, v in avg.items()}
            dom = max(avg, key=avg.get)
            portraits.append((bubble.name, len(tribes), dom, avg[dom]))

        for i in range(len(portraits)):
            for j in range(i + 1, len(portraits)):
                a, b = portraits[i], portraits[j]
                if a[2] == b[2] and abs(a[1] - b[1]) <= 1 and a[3] > 0.28 and b[3] > 0.28:
                    if mv.active_wormholes():
                        continue
                    key = f"echo:{a[2]}:{min(a[0], b[0])}:{max(a[0], b[0])}"
                    if key in self._echo_keys:
                        continue
                    self._echo_keys.add(key)
                    rec = self._remember(
                        key,
                        mv.tick,
                        f"Эхо без туннеля: {a[0]} и {b[0]} независимо вырастили "
                        f"племена с доминирующей эмоцией «{config.EMOTION_RU[a[2]]}»",
                    )
                    if rec:
                        out.append(rec)
        return out

    def _artifact_lattice(self, mv) -> List[PhenomenonRecord]:
        import math

        out = []
        for bubble in mv.bubbles:
            arts = bubble.artifacts
            if len(arts) < 3:
                continue
            authors = {art.author_id for art in arts}
            if len(authors) < 2:
                continue
            compact = 0
            for i, a in enumerate(arts):
                near = sum(
                    1
                    for j, b in enumerate(arts)
                    if i != j and math.hypot(a.x - b.x, a.y - b.y) < 10
                )
                if near >= 2:
                    compact += 1
            if compact >= 3:
                rec = self._remember(
                    f"lattice:{bubble.bubble_id}",
                    mv.tick,
                    f"{bubble.name}: {len(authors)} авторов сложили совместную "
                    f"решётку из {len(arts)} артефактов",
                )
                if rec:
                    out.append(rec)
        return out

    def _meme_speciation(self, mv) -> List[PhenomenonRecord]:
        """Пространственный раскол: заражённые сбились отдельно от чистых."""
        import math

        out = []
        for bubble in mv.bubbles:
            infected = [a for a in bubble.alive_agents() if a.infected_meme]
            clean = [a for a in bubble.alive_agents() if not a.infected_meme]
            if len(infected) < 3 or len(clean) < 2:
                continue
            ix = sum(a.x for a in infected) / len(infected)
            iy = sum(a.y for a in infected) / len(infected)
            cx = sum(a.x for a in clean) / len(clean)
            cy = sum(a.y for a in clean) / len(clean)
            sep = math.hypot(ix - cx, iy - cy)
            inf_spread = sum(math.hypot(a.x - ix, a.y - iy) for a in infected) / len(infected)
            if sep > 12 and inf_spread < sep * 0.55:
                memes = sorted({a.infected_meme for a in infected})
                rec = self._remember(
                    f"speciation:{bubble.bubble_id}",
                    mv.tick,
                    f"{bubble.name}: заражённые {memes} пространственно отделились "
                    f"от чистых (разрыв {sep:.1f})",
                )
                if rec:
                    out.append(rec)
        return out

    def _famine(self, mv) -> List[PhenomenonRecord]:
        out = []
        for bubble in mv.bubbles:
            recent = [
                d for d in bubble.death_log
                if d.reason == "истощение" and d.tick >= mv.tick - 12
            ]
            if len(recent) >= 3:
                rec = self._remember(
                    f"famine:{bubble.bubble_id}",
                    mv.tick,
                    f"{bubble.name}: голод снял {len(recent)} агентов за 12 часов",
                )
                if rec:
                    out.append(rec)
        return out

    def _hunt_cull(self, mv) -> List[PhenomenonRecord]:
        out = []
        for bubble in mv.bubbles:
            hunts = [d for d in bubble.death_log if d.reason == "охота"]
            if len(hunts) >= 2:
                rec = self._remember(
                    f"cull:{bubble.bubble_id}",
                    mv.tick,
                    f"{bubble.name}: охота доминирующих убила уже {len(hunts)} агентов",
                )
                if rec:
                    out.append(rec)
        return out

    def _necropolis(self, mv) -> List[PhenomenonRecord]:
        out = []
        for bubble in mv.bubbles:
            dead_ids = {a.agent_id for a in bubble.agents if not a.alive}
            orphans = [art for art in bubble.artifacts if art.author_id in dead_ids]
            if len(orphans) >= 2:
                rec = self._remember(
                    f"necropolis:{bubble.bubble_id}",
                    mv.tick,
                    f"{bubble.name}: {len(orphans)} артефактов остались после смерти авторов",
                )
                if rec:
                    out.append(rec)
        return out

    def _goal_extinction(self, mv) -> List[PhenomenonRecord]:
        """Цель исчезла, потому что её носители умерли — не потому что мем всех перекрасил."""
        out = []
        for bubble in mv.bubbles:
            if bubble.deaths < 3:
                continue
            alive = bubble.alive_agents()
            if not alive:
                continue
            infected = sum(1 for a in alive if a.infected_meme)
            if infected / len(alive) >= 0.5:
                continue
            live_goals = {a.goal for a in alive}
            for goal in config.GOALS:
                killed = sum(1 for d in bubble.death_log if d.goal == goal)
                if killed >= 2 and goal not in live_goals:
                    rec = self._remember(
                        f"extinct:{bubble.bubble_id}:{goal}",
                        mv.tick,
                        f"{bubble.name}: отбор вычеркнул «{config.GOAL_RU[goal]}» "
                        f"({killed} смертей с этой целью)",
                    )
                    if rec:
                        out.append(rec)
        return out

    def _scavenger_ring(self, mv) -> List[PhenomenonRecord]:
        import math

        out = []
        for bubble in mv.bubbles:
            bodies = [c for c in bubble.carcasses if c.energy > 0.5]
            if len(bodies) < 1:
                continue
            near = 0
            for agent in bubble.alive_agents():
                if any(math.hypot(agent.x - c.x, agent.y - c.y) < 5.5 for c in bodies):
                    near += 1
            if near >= 3:
                rec = self._remember(
                    f"scavenge:{bubble.bubble_id}",
                    mv.tick,
                    f"{bubble.name}: {near} живых кормятся на тушах ({len(bodies)} остатков)",
                )
                if rec:
                    out.append(rec)
        return out

    def _selection_lock(self, mv) -> List[PhenomenonRecord]:
        out = []
        for bubble in mv.bubbles:
            if bubble.deaths < 3:
                continue
            alive = bubble.alive_agents()
            if not (2 <= len(alive) <= 6):
                continue
            goals = {a.goal for a in alive}
            if len(goals) == 1:
                goal = next(iter(goals))
                rec = self._remember(
                    f"selection:{bubble.bubble_id}:{goal}",
                    mv.tick,
                    f"{bubble.name}: после {bubble.deaths} смертей выжили только "
                    f"носители цели «{config.GOAL_RU[goal]}» ({len(alive)} агентов)",
                )
                if rec:
                    out.append(rec)
        return out

    def _weather_mosaic(self, mv) -> List[PhenomenonRecord]:
        if not config.LOCAL_X_WEATHER:
            return []
        fields = [b.field for b in mv.bubbles if not b.collapsed]
        dominants = {f.dominant() for f in fields}
        if len(dominants) >= 4:
            rec = self._remember(
                "mosaic",
                mv.tick,
                "Локальные ленты разошлись: одновременно "
                + ", ".join(config.EMOTION_RU[d] for d in sorted(dominants)),
            )
            return [rec] if rec else []
        return []

    def _weather_strategy_lock(self, mv) -> List[PhenomenonRecord]:
        """Цель пузыря совпала с его лентой — отбор под локальную погоду."""
        if not config.LOCAL_X_WEATHER:
            return []
        mapping = {
            "fear": "survival",
            "anger": "dominance",
            "joy": "creativity",
            "surprise": "exploration",
            "disgust": "survival",
        }
        out = []
        for bubble in mv.bubbles:
            alive = bubble.alive_agents()
            if len(alive) < 3:
                continue
            expected = mapping.get(bubble.field.dominant())
            if not expected:
                continue
            share = sum(1 for a in alive if a.goal == expected) / len(alive)
            if share >= 0.7:
                rec = self._remember(
                    f"climate:{bubble.bubble_id}:{expected}",
                    mv.tick,
                    f"{bubble.name}: локальная погода «{config.EMOTION_RU[bubble.field.dominant()]}» "
                    f"удержала цель «{config.GOAL_RU[expected]}» ({share:.0%})",
                )
                if rec:
                    out.append(rec)
        return out

    def _culture_lineage(self, mv) -> List[PhenomenonRecord]:
        out = []
        for bubble in mv.bubbles:
            heirs = [
                a for a in bubble.alive_agents()
                if a.culture.generation >= 1 or (a.culture.origin_tribe and not a.tribe_id)
            ]
            if len(heirs) >= 2 and bubble.relics:
                rec = self._remember(
                    f"lineage:{bubble.bubble_id}",
                    mv.tick,
                    f"{bubble.name}: культура живёт после распада — "
                    f"{len(heirs)} носителей и {len(bubble.relics)} реликвий",
                )
                if rec:
                    out.append(rec)
            kids = [a for a in bubble.alive_agents() if a.culture.generation >= 1]
            if kids:
                rec = self._remember(
                    f"heritage:{bubble.bubble_id}",
                    mv.tick,
                    f"{bubble.name}: {len(kids)} агентов несут унаследованную культуру "
                    f"(макс. поколение {max(a.culture.generation for a in kids)})",
                )
                if rec:
                    out.append(rec)
        return out

    def to_dict(self) -> dict:
        return {k: v.to_dict() for k, v in self.seen.items()}

    @classmethod
    def from_dict(cls, data: dict) -> "EmergentDetector":
        det = cls()
        det.seen = {k: PhenomenonRecord.from_dict(v) for k, v in data.items()}
        return det


def _angle_diff(a: float, b: float) -> float:
    import math

    d = (a - b + math.pi) % (2 * math.pi) - math.pi
    return d
