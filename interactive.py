"""
Пульт наблюдения: реальные эмоции X → параллельные миры.

Запуск: python main.py --interactive --real-x
"""

from __future__ import annotations

import math
import os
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
    "joy": (255, 208, 70),
    "fear": (130, 110, 255),
    "anger": (255, 70, 70),
    "surprise": (80, 220, 255),
    "disgust": (150, 210, 90),
}

W, H = 1600, 920
SIDE = 460
TOP = 42
BOT = 70
MAP_W = W - SIDE
MAP_H = H - TOP - BOT


def _font(pygame, size: int, bold: bool = False):
    for name in ("segoeui", "segoe ui", "tahoma", "arial"):
        path = pygame.font.match_font(name, bold=bold)
        if path:
            return pygame.font.Font(path, size)
    return pygame.font.SysFont("arial", size, bold=bold)


def _wrap(text: str, n: int) -> List[str]:
    words = str(text).split()
    lines, cur = [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if len(trial) <= n:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines or [""]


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
        self.focus = -1
        self.selected: Optional[Tuple[int, str]] = None
        self.speed = 1
        self.acc = 0.0
        self.pulse = 0.0
        self.director = False
        self.typing = False
        self.inject_buf = ""
        self.feed_open = False
        self.message = "D режиссёр   I вброс   P закрепить   F страх×2   C очистить   Y синхро"

    def run(self, frames: int = 0, demo: bool = False) -> int:
        import pygame

        if self.headless:
            os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
        pygame.init()
        pygame.display.set_caption("Пульт · Живая мультивселенная Grok")
        screen = pygame.display.set_mode((W, H))
        clock = pygame.time.Clock()
        fonts = {
            "sm": _font(pygame, 13),
            "md": _font(pygame, 15, bold=True),
            "lg": _font(pygame, 20, bold=True),
            "tiny": _font(pygame, 12),
            "story": _font(pygame, 13),
        }
        buttons = self._make_buttons(pygame)
        os.makedirs(config.SNAPSHOTS_DIR, exist_ok=True)
        running = True
        frame = 0
        if demo:
            self.director = True
            self.speed = 1
            frames = max(frames, 100)
        while running:
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    running = False
                elif ev.type == pygame.KEYDOWN:
                    if self.typing:
                        self._type(ev, pygame)
                    else:
                        self._keydown(ev.key, pygame)
                elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1 and not self.typing:
                    self._click(ev.pos, buttons, pygame)
            if not self.mv.frozen:
                rate = 0.28 if self.director else float(max(1, self.speed))
                self.acc += rate / 30.0
                while self.acc >= 1.0:
                    self.mv.step()
                    self.acc -= 1.0
            self.pulse += 0.08 + 0.04 * self.mv.last_field.intensity
            self._draw(screen, fonts, buttons, pygame)
            pygame.display.flip()
            clock.tick(30)
            frame += 1
            if demo:
                self._demo_script(frame)
            if frames and frame >= frames:
                pygame.image.save(screen, os.path.join(config.SNAPSHOTS_DIR, "console_final.png"))
                running = False
        pygame.quit()
        return 0

    def _demo_script(self, frame: int) -> None:
        import pygame

        if frame == 20:
            self.focus = 5
            self.message = "демо: Пульсар — лента страха"
            pygame.image.save(pygame.display.get_surface(), os.path.join(config.SNAPSHOTS_DIR, "console_fear.png"))
        elif frame == 45:
            self.mv.amplify_current("fear", 2.0)
            self.message = "демо: усилить страх ×2"
            pygame.image.save(pygame.display.get_surface(), os.path.join(config.SNAPSHOTS_DIR, "console_amp.png"))
        elif frame == 70:
            self.focus = 0
            self.feed_open = True
            pygame.image.save(pygame.display.get_surface(), os.path.join(config.SNAPSHOTS_DIR, "console_feed.png"))
        elif frame == 85:
            self.focus = -1
            pygame.image.save(pygame.display.get_surface(), os.path.join(config.SNAPSHOTS_DIR, "console_overview.png"))

    def _make_buttons(self, pygame) -> List[Button]:
        labels = [
            ("Пауза", "pause"), ("Шаг", "step"), ("Режиссёр", "director"),
            ("Вброс", "inject"), ("Закрепить", "pin"), ("Страх×2", "amp"),
            ("Очистить", "clear"), ("Синхро", "sync"), ("Сохранить", "save"),
        ]
        buttons = []
        x = 10
        for text, act in labels:
            rect = pygame.Rect(x, H - BOT + 16, 112, 36)
            buttons.append(Button(rect, text, act))
            x += 118
        return buttons

    def _type(self, ev, pygame) -> None:
        if ev.key == pygame.K_ESCAPE:
            self.typing = False
            self.inject_buf = ""
        elif ev.key == pygame.K_RETURN:
            text = self.inject_buf.strip()
            self.typing = False
            self.inject_buf = ""
            if text:
                bid = self._target_bubble()
                self.message = self.mv.inject_post(text, [bid], force=1.4)
        elif ev.key == pygame.K_BACKSPACE:
            self.inject_buf = self.inject_buf[:-1]
        else:
            ch = ev.unicode
            if ch and ch.isprintable() and len(self.inject_buf) < 240:
                self.inject_buf += ch

    def _keydown(self, key, pygame) -> None:
        if key == pygame.K_ESCAPE:
            if self.feed_open:
                self.feed_open = False
            else:
                pygame.event.post(pygame.event.Event(pygame.QUIT))
        elif key == pygame.K_SPACE:
            self.mv.frozen = not self.mv.frozen
            self.message = "пауза" if self.mv.frozen else "время идёт"
        elif key == pygame.K_n:
            self.mv.frozen = True
            self.mv.step()
        elif key == pygame.K_d:
            self.director = not self.director
            self.message = "режим Режиссёр" if self.director else "обычный темп"
        elif key == pygame.K_i:
            self.typing = True
            self.inject_buf = ""
            self.message = "введите текст или URL поста, Enter — вбросить"
        elif key == pygame.K_p:
            self.message = self.mv.pin_emotion(self._target_bubble(), 20)
        elif key == pygame.K_f:
            self.message = self.mv.amplify_current("fear", 2.0)
        elif key == pygame.K_c:
            self.message = self.mv.clear_influence(self._target_bubble() if self.focus >= 0 else None)
        elif key == pygame.K_y:
            self.message = self.mv.sync_all()
        elif key == pygame.K_s:
            self.message = "сохранено " + save_state(self.mv)
        elif key == pygame.K_a:
            self._add_agent()
        elif key == pygame.K_t:
            self._force_tunnel()
        elif key == pygame.K_0:
            self.focus = -1
            self.feed_open = False
        elif pygame.K_1 <= key <= pygame.K_7:
            self.focus = key - pygame.K_1
            self.feed_open = True
        elif key in (pygame.K_PLUS, pygame.K_EQUALS):
            self.speed = min(10, self.speed + 1)
        elif key in (pygame.K_MINUS, pygame.K_KP_MINUS):
            self.speed = max(1, self.speed - 1)

    def _click(self, pos, buttons: List[Button], pygame) -> None:
        for btn in buttons:
            if btn.hit(pos):
                self._action(btn.action)
                return
        if pos[0] >= MAP_W:
            if self.focus >= 0:
                self.feed_open = not self.feed_open
            return
        if pos[1] < TOP or pos[1] >= H - BOT:
            return
        hit = self._hit_agent(pos)
        if hit:
            self.selected = hit
            self.focus = hit[0]
            self.feed_open = True
            return
        bid = self._hit_bubble(pos)
        if bid is not None:
            self.focus = bid
            self.feed_open = True
            self.selected = None
            return
        self.selected = None

    def _action(self, name: str) -> None:
        if name == "pause":
            self.mv.frozen = not self.mv.frozen
        elif name == "step":
            self.mv.frozen = True
            self.mv.step()
        elif name == "director":
            self.director = not self.director
            self.message = "режим Режиссёр" if self.director else "обычный темп"
        elif name == "inject":
            self.typing = True
            self.inject_buf = ""
        elif name == "pin":
            self.message = self.mv.pin_emotion(self._target_bubble(), 20)
        elif name == "amp":
            self.message = self.mv.amplify_current("fear", 2.0)
        elif name == "clear":
            self.message = self.mv.clear_influence(None if self.focus < 0 else self._target_bubble())
        elif name == "sync":
            self.message = self.mv.sync_all()
        elif name == "save":
            self.message = "сохранено " + save_state(self.mv)

    def _target_bubble(self) -> int:
        if self.focus >= 0:
            return self.focus
        if self.selected:
            return self.selected[0]
        return 0

    def _add_agent(self) -> None:
        bid = self._target_bubble()
        agent = self.mv.bubbles[bid].add_agent(self.mv.rng)
        if agent:
            self.mv.log.add(self.mv.tick, "spawn", f"+{agent.agent_id}", self.mv.bubbles[bid].name)
            self.message = f"+{agent.agent_id}"

    def _force_tunnel(self) -> None:
        a = self._target_bubble()
        b = (a + 3) % config.NUM_BUBBLES
        self.mv.maybe_open_wormhole(1.0, reason="пульт", a=a, b=b)

    def _layout(self) -> List[Tuple[int, int, int, float]]:
        if self.focus >= 0:
            cx, cy = MAP_W // 2, TOP + MAP_H // 2
            r = min(MAP_W, MAP_H) * 0.40
            scale = r / max(22.0, self.mv.bubbles[self.focus].physics.radius)
            return [(self.focus, cx, cy, scale)]
        coords = [
            (0.17, 0.18), (0.50, 0.18), (0.83, 0.18),
            (0.17, 0.52), (0.50, 0.52), (0.83, 0.52),
            (0.50, 0.86),
        ]
        out = []
        for i, (fx, fy) in enumerate(coords):
            cx = int(fx * MAP_W)
            cy = int(TOP + fy * (MAP_H * 0.84))
            out.append((i, cx, cy, 1.72))
        return out

    def _world_to_screen(self, bubble, x, y, cx, cy, scale):
        return int(cx + x * scale), int(cy + y * scale)

    def _hit_bubble(self, pos) -> Optional[int]:
        for bid, cx, cy, scale in self._layout():
            r = self.mv.bubbles[bid].physics.radius * scale
            if math.hypot(pos[0] - cx, pos[1] - cy) <= r + 10:
                return bid
        return None

    def _hit_agent(self, pos) -> Optional[Tuple[int, str]]:
        best, best_d = None, 12
        for bid, cx, cy, scale in self._layout():
            bubble = self.mv.bubbles[bid]
            for agent in bubble.alive_agents():
                sx, sy = self._world_to_screen(bubble, agent.x, agent.y, cx, cy, scale)
                d = math.hypot(pos[0] - sx, pos[1] - sy)
                if d < best_d:
                    best_d, best = d, (bid, agent.agent_id)
        return best

    def _draw(self, screen, fonts, buttons, pygame) -> None:
        screen.fill((8, 10, 18))
        pygame.draw.rect(screen, (10, 13, 24), (0, 0, MAP_W, H))
        pygame.draw.rect(screen, (14, 16, 28), (MAP_W, 0, SIDE, H))
        pygame.draw.rect(screen, (12, 14, 24), (0, H - BOT, W, BOT))
        mode = "РЕЖИССЁР" if self.director else ("ПАУЗА" if self.mv.frozen else f"{self.speed}×")
        title = fonts["lg"].render(f"ПУЛЬТ X  ·  мультивселенная  ·  t={self.mv.tick}  {mode}", True, (240, 236, 220))
        screen.blit(title, (18, 8))
        for bid, cx, cy, scale in self._layout():
            self._draw_bubble(screen, fonts, pygame, self.mv.bubbles[bid], cx, cy, scale)
        self._draw_sidebar(screen, fonts, pygame)
        for btn in buttons:
            pygame.draw.rect(screen, (36, 42, 68), btn.rect, border_radius=7)
            pygame.draw.rect(screen, (90, 100, 140), btn.rect, 1, border_radius=7)
            lab = fonts["sm"].render(btn.label, True, (230, 228, 214))
            screen.blit(lab, lab.get_rect(center=btn.rect.center))
        screen.blit(fonts["tiny"].render(self.message[:90], True, (170, 168, 150)), (1080, H - 42))
        if self.typing:
            self._draw_inject(screen, fonts, pygame)

    def _draw_bubble(self, screen, fonts, pygame, bubble: Bubble, cx: int, cy: int, scale: float) -> None:
        emo = bubble.field.dominant()
        col = EMO_RGB.get(emo, (80, 90, 110))
        shake = 0
        if emo == "anger":
            shake = int(5 * bubble.field.intensity * math.sin(self.pulse * 7))
        cx += shake
        r = max(22, int(bubble.physics.radius * scale))
        glow = pygame.Surface((r * 2 + 40, r * 2 + 40), pygame.SRCALPHA)
        pulse = 0.55 + 0.45 * math.sin(self.pulse)
        alpha = int(40 + 70 * bubble.field.intensity * pulse)
        pygame.draw.circle(glow, (*col, alpha), (r + 20, r + 20), r + 16)
        pygame.draw.circle(glow, (*col, min(180, alpha + 40)), (r + 20, r + 20), r + 4, 3)
        screen.blit(glow, (cx - r - 20, cy - r - 20))
        fill = (12 + col[0] // 10, 14 + col[1] // 10, 22 + col[2] // 10)
        pygame.draw.circle(screen, fill, (cx, cy), r)
        pygame.draw.circle(screen, col, (cx, cy), r, 3)
        # волны
        for k in (1, 2):
            wr = r + int(10 * k + 8 * math.sin(self.pulse + k))
            pygame.draw.circle(screen, col, (cx, cy), wr, 1)
        if bubble.pin_ttl > 0:
            pygame.draw.circle(screen, (255, 230, 140), (cx, cy), r + 6, 1)
        for spring in bubble.springs:
            sx, sy = self._world_to_screen(bubble, spring.x, spring.y, cx, cy, scale)
            pygame.draw.circle(screen, (50, 160, 140), (sx, sy), max(4, int(config.SPRING_RADIUS * scale)), 1)
        for art in bubble.artifacts:
            ax, ay = self._world_to_screen(bubble, art.x, art.y, cx, cy, scale)
            pygame.draw.circle(screen, (255, 240, 180), (ax, ay), 5)
        for p in bubble.particles:
            px, py = self._world_to_screen(bubble, p.x, p.y, cx, cy, scale)
            pygame.draw.circle(screen, (180, 240, 255), (px, py), 2)
        for relic in bubble.relics:
            rx, ry = self._world_to_screen(bubble, relic.x, relic.y, cx, cy, scale)
            pygame.draw.rect(screen, (200, 170, 90), (rx - 4, ry - 4, 8, 8), 1)
        for wh in self.mv.active_wormholes():
            mouth = wh.mouth(bubble.bubble_id)
            if not mouth:
                continue
            mx, my = self._world_to_screen(bubble, mouth[0], mouth[1], cx, cy, scale)
            pygame.draw.circle(screen, (255, 160, 60), (mx, my), max(6, int(config.WORMHOLE_MOUTH_RADIUS * scale)), 2)
        lift = 3 if emo == "joy" else 0
        for agent in bubble.alive_agents():
            ax, ay = self._world_to_screen(bubble, agent.x, agent.y, cx, cy, scale)
            ay -= lift
            color = GOAL_RGB.get(agent.goal, (255, 255, 255))
            rad = 5 if self.focus < 0 else 7
            pygame.draw.circle(screen, color, (ax, ay), rad)
            if self.selected and self.selected[1] == agent.agent_id:
                pygame.draw.circle(screen, (255, 255, 255), (ax, ay), rad + 4, 1)
        tag = f"{bubble.name}  ·  {config.EMOTION_RU[emo].upper()}  {bubble.field.intensity:.2f}"
        if bubble.pin_ttl:
            tag += f"  PIN {bubble.pin_ttl}"
        lab = fonts["sm"].render(tag, True, col)
        screen.blit(lab, (cx - lab.get_width() // 2, cy - r - 20))

    def _draw_sidebar(self, screen, fonts, pygame) -> None:
        x0 = MAP_W + 16
        y = 12
        screen.blit(fonts["md"].render("ТЕКУЩЕЕ ВЛИЯНИЕ X", True, (255, 220, 130)), (x0, y))
        y += 24
        focus = self.mv.bubbles[self._target_bubble()] if self.focus >= 0 else None
        posts = (focus.field.posts if focus else self.mv.last_field.posts)[:5]
        if not posts and focus:
            posts = focus.field.posts[:5]
        header = focus.name if focus else "ансамбль"
        screen.blit(fonts["tiny"].render(f"лента: {header}", True, (180, 176, 160)), (x0, y))
        y += 18
        show = posts if (self.feed_open or self.focus >= 0) else posts[:3]
        for post in show:
            col = EMO_RGB.get(post.get("emotion", "joy"), (200, 200, 200))
            meta = f"@{post.get('author', '?')}  {post.get('likes', 0)}♥  {post.get('reposts', 0)}↻  {config.EMOTION_RU.get(post.get('emotion'), '')}"
            screen.blit(fonts["tiny"].render(meta, True, col), (x0, y))
            y += 15
            for line in _wrap(post.get("text", ""), 48)[:2]:
                screen.blit(fonts["tiny"].render(line, True, (220, 216, 200)), (x0, y))
                y += 14
            y += 6
            if y > 430:
                break
        y = max(y, 360)
        pygame.draw.line(screen, (40, 44, 60), (MAP_W + 10, y), (W - 10, y), 1)
        y += 8
        screen.blit(fonts["md"].render("НАРРАТИВ", True, (255, 220, 130)), (x0, y))
        y += 20
        for item in self.mv.story.recent(7):
            col = EMO_RGB.get(item["kind"], (200, 196, 180))
            body = f"t={item['tick']:03d}  {item['text']}"
            for line in _wrap(body, 50)[:3]:
                screen.blit(fonts["story"].render(line, True, col), (x0, y))
                y += 15
            y += 4
            if y > 720:
                break
        y = 740
        pygame.draw.line(screen, (40, 44, 60), (MAP_W + 10, y), (W - 10, y), 1)
        y += 8
        screen.blit(fonts["md"].render("АГЕНТ", True, (255, 220, 130)), (x0, y))
        y += 18
        agent = self._selected_agent()
        if not agent:
            screen.blit(fonts["tiny"].render("кликните агента или пузырь", True, (140, 136, 120)), (x0, y))
            return
        bits = [
            f"{agent.agent_id}  {config.GOAL_RU[agent.goal]}  E={agent.energy:.0f}",
            f"культура: {agent.culture.summary()}",
            "посты, которые его задели:",
        ]
        for line in bits:
            screen.blit(fonts["tiny"].render(line[:52], True, (220, 216, 200)), (x0, y))
            y += 15
        for post in agent.influenced_posts[:3]:
            screen.blit(
                fonts["tiny"].render(
                    f"  @{post.get('author', '?')}: {_wrap(post.get('text', ''), 40)[0]}",
                    True,
                    EMO_RGB.get(post.get("emotion"), (180, 180, 180)),
                ),
                (x0, y),
            )
            y += 14

    def _draw_inject(self, screen, fonts, pygame) -> None:
        box = pygame.Rect(80, H // 2 - 50, MAP_W - 160, 100)
        pygame.draw.rect(screen, (20, 22, 36), box, border_radius=10)
        pygame.draw.rect(screen, (255, 220, 130), box, 2, border_radius=10)
        screen.blit(fonts["md"].render("ВБРОСИТЬ ПОСТ", True, (255, 220, 130)), (box.x + 16, box.y + 10))
        screen.blit(fonts["sm"].render(self.inject_buf + "▌", True, (240, 236, 220)), (box.x + 16, box.y + 44))
        screen.blit(fonts["tiny"].render("Enter — применить к выбранному пузырю   Esc — отмена", True, (160, 156, 140)), (box.x + 16, box.y + 74))

    def _selected_agent(self):
        if not self.selected:
            return None
        bid, aid = self.selected
        for agent in self.mv.bubbles[bid].agents:
            if agent.agent_id == aid:
                return agent
        return None


def run_interactive(mv: Multiverse, headless: bool = False, frames: int = 0, demo: bool = False) -> int:
    return InteractiveApp(mv, headless=headless).run(frames=frames, demo=demo)
