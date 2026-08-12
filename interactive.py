"""
Интерактивная карта мультивселенной на Pygame.

Запуск: python main.py --interactive
        python main.py --interactive --real-x
"""

from __future__ import annotations

import math
import os
import sys
from typing import List, Optional, Tuple

import config
from persistence import save_state
from universe import Bubble, Multiverse

GOAL_RGB = {
    "survival": (61, 214, 198),
    "exploration": (122, 162, 255),
    "dominance": (255, 107, 107),
    "creativity": (244, 201, 93),
}
EMO_RGB = {
    "joy": (244, 201, 93),
    "fear": (123, 108, 255),
    "anger": (255, 77, 77),
    "surprise": (79, 210, 255),
    "disgust": (139, 207, 106),
}

W, H = 1400, 860
SIDE = 360
TOP = 36
BOT = 58
MAP_W = W - SIDE
MAP_H = H - TOP - BOT


def _font(pygame, size: int, bold: bool = False):
    names = ("segoeui", "segoe ui", "tahoma", "arial", "dejavusans")
    for name in names:
        path = pygame.font.match_font(name, bold=bold)
        if path:
            return pygame.font.Font(path, size)
    return pygame.font.SysFont("arial", size, bold=bold)


class Button:
    def __init__(self, rect, label: str, action: str):
        self.rect = rect
        self.label = label
        self.action = action

    def hit(self, pos) -> bool:
        return self.rect.collidepoint(pos)


class InteractiveApp:
    def __init__(self, mv: Multiverse, headless: bool = False):
        self.mv = mv
        self.headless = headless
        self.focus = -1  # -1 обзор, 0..6 пузырь
        self.selected: Optional[Tuple[int, str]] = None
        self.speed = 1
        self.acc = 0.0
        self.message = "пробел — пауза   0 обзор   1–7 пузыри   клик по агенту"
        self.event_kind = 0
        self.event_kinds = ("joy", "fear", "anger", "surprise", "disgust", "divine", "meme")

    def run(self, frames: int = 0) -> int:
        import pygame

        if self.headless:
            os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
        pygame.init()
        pygame.display.set_caption("Живая мультивселенная Grok")
        screen = pygame.display.set_mode((W, H))
        clock = pygame.time.Clock()
        fonts = {
            "sm": _font(pygame, 13),
            "md": _font(pygame, 15),
            "lg": _font(pygame, 18, bold=True),
            "tiny": _font(pygame, 12),
        }
        buttons = self._make_buttons(pygame)
        running = True
        frame = 0
        while running:
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    running = False
                elif ev.type == pygame.KEYDOWN:
                    self._keydown(ev.key, pygame)
                elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                    self._click(ev.pos, buttons, pygame)
            if not self.mv.frozen:
                self.acc += max(1, self.speed) / 30.0
                while self.acc >= 1.0:
                    self.mv.step()
                    self.acc -= 1.0
            self._draw(screen, fonts, buttons, pygame)
            pygame.display.flip()
            clock.tick(30)
            frame += 1
            if frames and frame >= frames:
                path = os.path.join(config.SNAPSHOTS_DIR, "interactive_preview.png")
                os.makedirs(config.SNAPSHOTS_DIR, exist_ok=True)
                pygame.image.save(screen, path)
                running = False
        pygame.quit()
        return 0

    def _make_buttons(self, pygame) -> List[Button]:
        labels = [
            ("Пауза", "pause"),
            ("Шаг", "step"),
            ("Скор+", "faster"),
            ("Скор−", "slower"),
            ("Событие", "event"),
            ("+Агент", "add"),
            ("Туннель", "tunnel"),
            ("Сохранить", "save"),
        ]
        buttons = []
        x = 12
        for text, act in labels:
            rect = pygame.Rect(x, H - BOT + 12, 108, 34)
            buttons.append(Button(rect, text, act))
            x += 116
        return buttons

    def _keydown(self, key, pygame) -> None:
        if key == pygame.K_ESCAPE:
            pygame.event.post(pygame.event.Event(pygame.QUIT))
        elif key == pygame.K_SPACE:
            self.mv.frozen = not self.mv.frozen
            self.message = "пауза" if self.mv.frozen else "время идёт"
        elif key == pygame.K_n:
            self.mv.frozen = True
            self.mv.step()
            self.message = f"шаг → t={self.mv.tick}"
        elif key in (pygame.K_PLUS, pygame.K_EQUALS, pygame.K_KP_PLUS):
            self.speed = min(10, self.speed + 1)
            self.message = f"скорость {self.speed}×"
        elif key in (pygame.K_MINUS, pygame.K_KP_MINUS):
            self.speed = max(1, self.speed - 1)
            self.message = f"скорость {self.speed}×"
        elif key == pygame.K_s:
            path = save_state(self.mv)
            self.message = f"сохранено {path}"
        elif key == pygame.K_a:
            self._add_agent()
        elif key == pygame.K_t:
            self._force_tunnel()
        elif key == pygame.K_e:
            self._fire_event()
        elif key == pygame.K_0:
            self.focus = -1
            self.message = "обзор всех пузырей"
        elif pygame.K_1 <= key <= pygame.K_7:
            self.focus = key - pygame.K_1
            self.message = f"пузырь {config.BUBBLE_NAMES[self.focus]}"

    def _click(self, pos, buttons: List[Button], pygame) -> None:
        for btn in buttons:
            if btn.hit(pos):
                self._action(btn.action)
                return
        if pos[0] >= MAP_W or pos[1] < TOP or pos[1] >= H - BOT:
            return
        hit = self._hit_agent(pos)
        if hit:
            self.selected = hit
            self.focus = hit[0]
            self.message = f"агент {hit[1]}"
            return
        if self.focus < 0:
            bid = self._hit_bubble(pos)
            if bid is not None:
                self.focus = bid
                self.message = f"пузырь {config.BUBBLE_NAMES[bid]}"
                return
        self.selected = None

    def _action(self, name: str) -> None:
        if name == "pause":
            self.mv.frozen = not self.mv.frozen
            self.message = "пауза" if self.mv.frozen else "время идёт"
        elif name == "step":
            self.mv.frozen = True
            self.mv.step()
            self.message = f"шаг → t={self.mv.tick}"
        elif name == "faster":
            self.speed = min(10, self.speed + 1)
            self.message = f"скорость {self.speed}×"
        elif name == "slower":
            self.speed = max(1, self.speed - 1)
            self.message = f"скорость {self.speed}×"
        elif name == "event":
            self._fire_event()
        elif name == "add":
            self._add_agent()
        elif name == "tunnel":
            self._force_tunnel()
        elif name == "save":
            path = save_state(self.mv)
            self.message = f"сохранено {path}"

    def _target_bubble(self) -> int:
        if self.focus >= 0:
            return self.focus
        if self.selected:
            return self.selected[0]
        return int(self.mv.rng.integers(0, config.NUM_BUBBLES))

    def _add_agent(self) -> None:
        bid = self._target_bubble()
        agent = self.mv.bubbles[bid].add_agent(self.mv.rng)
        if agent:
            self.mv.log.add(self.mv.tick, "spawn", f"оператор добавил {agent.agent_id}", self.mv.bubbles[bid].name)
            self.message = f"+{agent.agent_id} в {self.mv.bubbles[bid].name}"
        else:
            self.message = "не удалось добавить агента"

    def _force_tunnel(self) -> None:
        a = self._target_bubble()
        b = (a + 1 + int(self.mv.rng.integers(0, 6))) % config.NUM_BUBBLES
        wh = self.mv.maybe_open_wormhole(1.0, reason="приказ оператора", a=a, b=b)
        self.message = "туннель открыт" if wh else "туннель не открылся"

    def _fire_event(self) -> None:
        kind = self.event_kinds[self.event_kind]
        self.event_kind = (self.event_kind + 1) % len(self.event_kinds)
        bid = self._target_bubble()
        self.message = self.mv.create_event(kind, bid)

    def _layout(self) -> List[Tuple[int, int, int, int]]:
        """(bubble_id, cx, cy, scale_px_per_unit) для видимых пузырей."""
        slots = []
        if self.focus >= 0:
            cx, cy = MAP_W // 2, TOP + MAP_H // 2
            r = min(MAP_W, MAP_H) * 0.38
            scale = r / max(config.BASE_RADIUS, self.mv.bubbles[self.focus].physics.radius)
            slots.append((self.focus, cx, cy, scale))
            return slots
        coords = [
            (0.18, 0.22), (0.50, 0.22), (0.82, 0.22),
            (0.18, 0.58), (0.50, 0.58), (0.82, 0.58),
            (0.50, 0.90),
        ]
        for i, (fx, fy) in enumerate(coords[:7]):
            cx = int(fx * MAP_W)
            cy = int(TOP + fy * (MAP_H * 0.78))
            scale = 2.15
            slots.append((i, cx, cy, scale))
        return slots

    def _world_to_screen(self, bubble: Bubble, x: float, y: float, cx: int, cy: int, scale: float) -> Tuple[int, int]:
        return int(cx + x * scale), int(cy + y * scale)

    def _hit_bubble(self, pos) -> Optional[int]:
        for bid, cx, cy, scale in self._layout():
            bubble = self.mv.bubbles[bid]
            r = bubble.physics.radius * scale
            if math.hypot(pos[0] - cx, pos[1] - cy) <= r + 8:
                return bid
        return None

    def _hit_agent(self, pos) -> Optional[Tuple[int, str]]:
        best = None
        best_d = 10
        for bid, cx, cy, scale in self._layout():
            bubble = self.mv.bubbles[bid]
            for agent in bubble.alive_agents():
                sx, sy = self._world_to_screen(bubble, agent.x, agent.y, cx, cy, scale)
                d = math.hypot(pos[0] - sx, pos[1] - sy)
                if d < best_d:
                    best_d = d
                    best = (bid, agent.agent_id)
        return best

    def _draw(self, screen, fonts, buttons, pygame) -> None:
        screen.fill((11, 16, 32))
        pygame.draw.rect(screen, (14, 20, 38), (0, 0, MAP_W, H))
        pygame.draw.rect(screen, (18, 25, 44), (MAP_W, 0, SIDE, H))
        pygame.draw.rect(screen, (16, 22, 40), (0, H - BOT, W, BOT))
        title = fonts["lg"].render(
            f"Живая мультивселенная Grok   t={self.mv.tick}   "
            f"{'ПАУЗА' if self.mv.frozen else f'{self.speed}×'}",
            True,
            (232, 238, 248),
        )
        screen.blit(title, (16, 8))
        for bid, cx, cy, scale in self._layout():
            self._draw_bubble(screen, fonts, pygame, self.mv.bubbles[bid], cx, cy, scale)
        self._draw_sidebar(screen, fonts, pygame)
        for btn in buttons:
            pygame.draw.rect(screen, (40, 56, 88), btn.rect, border_radius=6)
            pygame.draw.rect(screen, (80, 100, 140), btn.rect, 1, border_radius=6)
            lab = fonts["sm"].render(btn.label, True, (230, 236, 246))
            screen.blit(lab, lab.get_rect(center=btn.rect.center))
        msg = fonts["tiny"].render(self.message, True, (170, 180, 196))
        screen.blit(msg, (950, H - 38))

    def _draw_bubble(self, screen, fonts, pygame, bubble: Bubble, cx: int, cy: int, scale: float) -> None:
        r = max(18, int(bubble.physics.radius * scale))
        emo = EMO_RGB.get(bubble.field.dominant(), (80, 90, 110))
        fill = (18 + emo[0] // 12, 22 + emo[1] // 12, 36 + emo[2] // 12)
        pygame.draw.circle(screen, fill, (cx, cy), r)
        pygame.draw.circle(screen, emo, (cx, cy), r, 2)
        for spring in bubble.springs:
            sx, sy = self._world_to_screen(bubble, spring.x, spring.y, cx, cy, scale)
            pygame.draw.circle(screen, (40, 140, 120), (sx, sy), max(4, int(config.SPRING_RADIUS * scale)), 1)
        for art in bubble.artifacts:
            ax, ay = self._world_to_screen(bubble, art.x, art.y, cx, cy, scale)
            pygame.draw.circle(screen, (248, 240, 200), (ax, ay), 4)
        for relic in bubble.relics:
            rx, ry = self._world_to_screen(bubble, relic.x, relic.y, cx, cy, scale)
            pygame.draw.rect(screen, (180, 150, 90), (rx - 4, ry - 4, 8, 8), 1)
        for wh in self.mv.active_wormholes():
            mouth = wh.mouth(bubble.bubble_id)
            if mouth is None:
                continue
            mx, my = self._world_to_screen(bubble, mouth[0], mouth[1], cx, cy, scale)
            pygame.draw.circle(screen, (255, 159, 67), (mx, my), max(5, int(config.WORMHOLE_MOUTH_RADIUS * scale)), 1)
        for agent in bubble.alive_agents():
            ax, ay = self._world_to_screen(bubble, agent.x, agent.y, cx, cy, scale)
            color = GOAL_RGB.get(agent.goal, (255, 255, 255))
            rad = 4 if self.focus < 0 else 6
            pygame.draw.circle(screen, color, (ax, ay), rad)
            if self.selected and self.selected[1] == agent.agent_id:
                pygame.draw.circle(screen, (255, 255, 255), (ax, ay), rad + 3, 1)
        name = fonts["tiny"].render(
            f"{bubble.name}  {config.EMOTION_RU[bubble.field.dominant()]} {bubble.field.intensity:.2f}",
            True,
            (210, 218, 230),
        )
        screen.blit(name, (cx - name.get_width() // 2, cy - r - 16))

    def _draw_sidebar(self, screen, fonts, pygame) -> None:
        x0 = MAP_W + 16
        y = 16
        sm = self.mv.summary()
        lines = [
            f"живых {sm['alive']}   роды {sm['births']}   смерти {sm['deaths']}",
            f"племена {sm['tribes']}   цив {sm['civs']}   туннели {sm['wormholes']}",
            f"Ē {sm.get('avg_energy', 0):.1f}   феномены {sm['phenomena']}",
        ]
        hdr = fonts["md"].render("Статистика", True, (232, 238, 248))
        screen.blit(hdr, (x0, y))
        y += 24
        for line in lines:
            screen.blit(fonts["tiny"].render(line, True, (200, 208, 220)), (x0, y))
            y += 16
        y += 8
        screen.blit(fonts["md"].render("Локальные ленты", True, (232, 238, 248)), (x0, y))
        y += 22
        for bubble in self.mv.bubbles:
            bar_w = 200
            pygame.draw.rect(screen, (30, 38, 56), (x0, y + 4, bar_w, 10), border_radius=3)
            fill = int(bar_w * bubble.field.intensity)
            pygame.draw.rect(screen, EMO_RGB[bubble.field.dominant()], (x0, y + 4, fill, 10), border_radius=3)
            label = f"{bubble.name:<10} {config.EMOTION_RU[bubble.field.dominant()]}"
            screen.blit(fonts["tiny"].render(label, True, (210, 218, 228)), (x0 + bar_w + 8, y))
            y += 18
        y += 10
        screen.blit(fonts["md"].render("События", True, (232, 238, 248)), (x0, y))
        y += 20
        for ev in self.mv.log.recent(8):
            col = (244, 201, 93) if ev.emergent else (180, 188, 200)
            text = ev.render()
            if len(text) > 42:
                text = text[:41] + "…"
            screen.blit(fonts["tiny"].render(text, True, col), (x0, y))
            y += 15
        y += 10
        screen.blit(fonts["md"].render("Агент", True, (232, 238, 248)), (x0, y))
        y += 20
        agent = self._selected_agent()
        if agent is None:
            screen.blit(fonts["tiny"].render("кликните агента на карте", True, (140, 148, 162)), (x0, y))
            return
        info = [
            f"{agent.agent_id}  gen{agent.generation}  {config.GOAL_RU[agent.goal]}",
            f"E={agent.energy:.1f}  возраст={agent.age}  племя={agent.tribe_id or '—'}",
            f"мем={agent.infected_meme or '—'}",
            f"культура: {agent.culture.summary()}",
            f"уклон: " + " ".join(f"{k[:3]}={agent.culture.emotion_bias.get(k, 0):+.2f}" for k in config.EMOTIONS),
            f"места: {len(agent.culture.landmarks)}  предки={'+'.join(agent.parent_ids) or '—'}",
        ]
        if agent.memory:
            last = agent.memory[-1]
            info.append(f"память: {last.kind} — {last.text[:40]}")
        for line in info:
            screen.blit(fonts["tiny"].render(line[:48], True, (210, 218, 228)), (x0, y))
            y += 16

    def _selected_agent(self):
        if not self.selected:
            return None
        bid, aid = self.selected
        for agent in self.mv.bubbles[bid].agents:
            if agent.agent_id == aid:
                return agent
        return None


def run_interactive(mv: Multiverse, headless: bool = False, frames: int = 0) -> int:
    return InteractiveApp(mv, headless=headless).run(frames=frames)
