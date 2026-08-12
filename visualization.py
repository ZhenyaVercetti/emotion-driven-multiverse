"""
Дашборд мультивселенной на matplotlib.

Карта 7 пузырей, эмоциональный фон, статистика агентов,
лента emergent-событий. Кадры сохраняются в snapshots/dashboard.
"""

from __future__ import annotations

import os
from typing import Optional

import matplotlib

# Без дисплея (тесты, сервер) рисуем в файл.
if os.environ.get("EDM_HEADLESS", "0") == "1":
    matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyBboxPatch
import numpy as np

import config
from universe import Multiverse


GOAL_COLOR = {
    "survival": "#3dd6c6",
    "exploration": "#7aa2ff",
    "dominance": "#ff6b6b",
    "creativity": "#f4c95d",
}
EMOTION_COLOR = {
    "joy": "#f4c95d",
    "fear": "#7b6cff",
    "anger": "#ff4d4d",
    "surprise": "#4fd2ff",
    "disgust": "#8bcf6a",
}
BUBBLE_EDGE = "#9aa4b5"


def _style(fig) -> None:
    fig.patch.set_facecolor("#0b1020")


def render_dashboard(mv: Multiverse, path: Optional[str] = None, show: bool = False) -> str:
    os.makedirs(config.DASHBOARD_DIR, exist_ok=True)
    if path is None:
        path = os.path.join(config.DASHBOARD_DIR, f"tick_{mv.tick:04d}.png")

    fig = plt.figure(figsize=(16.5, 10.2), dpi=120)
    _style(fig)
    gs = fig.add_gridspec(
        4, 4,
        height_ratios=[1.05, 1.05, 0.85, 0.95],
        width_ratios=[1, 1, 1, 1.15],
        hspace=0.38,
        wspace=0.28,
        left=0.04, right=0.98, top=0.90, bottom=0.05,
    )

    # 7 пузырей: 2 ряда по 4, последняя ячейка второго ряда — эмоции.
    slots = [
        gs[0, 0], gs[0, 1], gs[0, 2], gs[0, 3],
        gs[1, 0], gs[1, 1], gs[1, 2],
    ]
    for i, bubble in enumerate(mv.bubbles):
        ax = fig.add_subplot(slots[i])
        _draw_bubble(ax, mv, bubble)

    ax_em = fig.add_subplot(gs[1, 3])
    _draw_emotions(ax_em, mv)

    ax_stats = fig.add_subplot(gs[2, :])
    _draw_stats(ax_stats, mv)

    ax_log = fig.add_subplot(gs[3, :])
    _draw_log(ax_log, mv)

    field = mv.last_field
    title = (
        f"Живая мультивселенная Grok   ·   тик {mv.tick}  "
        f"({mv.tick} космических часов)   ·   "
        f"{field.source_label}   ·   I={field.intensity:.2f}"
    )
    fig.suptitle(title, color="#e8eef8", fontsize=13, fontweight="bold", y=0.97)
    fig.text(
        0.04, 0.925,
        "цели:  бирюза=выживание   синий=исследование   алый=доминирование   янтарь=творчество   "
        "○ племя   ◇ цивилизация   ✦ туннель   * артефакт   + скважина   × туша",
        color="#8b95a8", fontsize=8,
    )

    fig.savefig(path, facecolor=fig.get_facecolor())
    if show:
        plt.show()
    else:
        plt.close(fig)
    return path


def _panel(ax, title: str) -> None:
    ax.set_facecolor("#12192c")
    ax.set_title(title, color="#d5deea", fontsize=9, pad=6, loc="left")
    for spine in ax.spines.values():
        spine.set_color("#2a3550")
    ax.tick_params(colors="#7d8798", labelsize=7)


def _draw_bubble(ax, mv: Multiverse, bubble) -> None:
    r = bubble.physics.radius
    local = config.EMOTION_RU.get(bubble.field.dominant(), "?")
    title = f"{bubble.name}  ·  {len(bubble.alive_agents())} живых  ·  {local} {bubble.field.intensity:.2f}"
    if bubble.collapsed:
        title += "  [коллапс]"
    _panel(ax, title)
    ax.set_aspect("equal")
    lim = max(config.BASE_RADIUS, r) * 1.18
    ax.set_xlim(-lim, lim)
    ax.set_ylim(-lim, lim)
    ax.set_xticks([])
    ax.set_yticks([])

    edge = "#ff6b6b" if bubble.collapsed else BUBBLE_EDGE
    ring = Circle((0, 0), r, fill=False, lw=1.2, ec=edge, alpha=0.85)
    glow = Circle((0, 0), r, fill=True, fc="#1b2440", alpha=0.55)
    ax.add_patch(glow)
    ax.add_patch(ring)

    # Туннельные устья.
    for wh in mv.active_wormholes():
        if bubble.bubble_id in (wh.a, wh.b):
            mx, my = wh.mouth(bubble.bubble_id)
            ax.scatter([mx], [my], s=90, marker="x", c="#ff9f43", linewidths=1.6, zorder=5)
            mouth = Circle((mx, my), config.WORMHOLE_MOUTH_RADIUS, fill=False, ec="#ff9f43", ls="--", lw=0.8)
            ax.add_patch(mouth)

    for spring in bubble.springs:
        well = Circle((spring.x, spring.y), config.SPRING_RADIUS, fill=True, fc="#1f6f5b", alpha=0.18, zorder=1)
        rim = Circle((spring.x, spring.y), config.SPRING_RADIUS, fill=False, ec="#3dd6c6", lw=0.7, ls=":", zorder=1)
        ax.add_patch(well)
        ax.add_patch(rim)
        ax.scatter([spring.x], [spring.y], s=36, marker="P", c="#3dd6c6", zorder=3, edgecolors="#0b1020", linewidths=0.4)

    for art in bubble.artifacts:
        ax.scatter([art.x], [art.y], s=28 + 40 * art.power, marker="*", c="#f8f0c8", zorder=4, alpha=0.9)

    if bubble.carcasses:
        cx = [c.x for c in bubble.carcasses]
        cy = [c.y for c in bubble.carcasses]
        cs = [12 + 2.2 * c.energy for c in bubble.carcasses]
        ax.scatter(cx, cy, s=cs, marker="x", c="#c0894a", zorder=3, alpha=0.85, linewidths=1.1)

    for p in bubble.particles:
        ax.scatter([p.x], [p.y], s=8, c="#9be7ff", alpha=0.6, zorder=2)

    xs, ys, cs, ss, mk = [], [], [], [], []
    for agent in bubble.alive_agents():
        xs.append(agent.x)
        ys.append(agent.y)
        cs.append(GOAL_COLOR.get(agent.goal, "#ffffff"))
        ss.append(22 + min(40, agent.energy * 0.18))
        if agent.tribe_id and any(t.is_civilization and t.tribe_id == agent.tribe_id for t in bubble.social.tribes()):
            mk.append("D")
        elif agent.tribe_id:
            mk.append("o")
        else:
            mk.append(".")
    # matplotlib не любит смешанные маркеры в одном scatter — рисуем по группам.
    from collections import defaultdict

    groups = defaultdict(lambda: {"x": [], "y": [], "c": [], "s": []})
    for x, y, c, s, m in zip(xs, ys, cs, ss, mk):
        groups[m]["x"].append(x)
        groups[m]["y"].append(y)
        groups[m]["c"].append(c)
        groups[m]["s"].append(s)
    for marker, payload in groups.items():
        ax.scatter(payload["x"], payload["y"], s=payload["s"], c=payload["c"], marker=marker, zorder=6, edgecolors="#0b1020", linewidths=0.3)

    # Мини-подпись энтропии / G.
    ax.text(
        0.02, 0.04,
        f"G={bubble.physics.effective_g():.2f}  S={bubble.physics.effective_entropy():.2f}  †{bubble.deaths}",
        transform=ax.transAxes, color="#8b95a8", fontsize=7,
    )


def _draw_emotions(ax, mv: Multiverse) -> None:
    if config.LOCAL_X_WEATHER:
        _panel(ax, "Локальные ленты X")
        names = [b.name for b in mv.bubbles]
        vals = [b.field.intensity for b in mv.bubbles]
        colors = [EMOTION_COLOR.get(b.field.dominant(), "#888") for b in mv.bubbles]
        ax.barh(names[::-1], vals[::-1], color=colors[::-1], height=0.62)
        ax.set_xlim(0, 1)
        ax.set_xlabel("интенсивность", color="#7d8798", fontsize=8)
        for spine_name in ("top", "right"):
            ax.spines[spine_name].set_visible(False)
        for i, bubble in enumerate(mv.bubbles):
            y = len(mv.bubbles) - 1 - i
            tag = config.EMOTION_RU[bubble.field.dominant()][:4]
            ax.text(min(0.97, bubble.field.intensity + 0.02), y, tag, va="center", color="#d5deea", fontsize=7)
        return
    _panel(ax, "Эмоциональный фон X")
    field = mv.last_field
    names = list(config.EMOTIONS)
    vals = [getattr(field, n) for n in names]
    colors = [EMOTION_COLOR[n] for n in names]
    labels = [config.EMOTION_RU[n] for n in names]
    ax.barh(labels, vals, color=colors, height=0.62)
    ax.set_xlim(0, 1)
    ax.set_xlabel("доля", color="#7d8798", fontsize=8)
    for spine_name in ("top", "right"):
        ax.spines[spine_name].set_visible(False)
    ax.axvline(field.intensity, color="#e8eef8", ls=":", lw=0.9, alpha=0.7)
    ax.text(field.intensity, 4.6, f" I={field.intensity:.2f}", color="#e8eef8", fontsize=7)
    if field.divine:
        ax.text(0.98, 0.08, "DIVINE", transform=ax.transAxes, ha="right", color="#f4c95d", fontsize=8, fontweight="bold")


def _draw_stats(ax, mv: Multiverse) -> None:
    _panel(ax, "Статистика агентов по пузырям")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    header = f"{'пузырь':<14}{'живы':>6}{'роды':>6}{'смерти':>8}{'Ē':>7}{'погода':<10}{'I':>5}{'плем':>5}{'цив':>4}  цели"
    lines = [header, "-" * 96]
    for st in (b.stats() for b in mv.bubbles):
        goals = st["goals"]
        gtxt = (
            f"выж {goals['survival']}  "
            f"иссл {goals['exploration']}  "
            f"дом {goals['dominance']}  "
            f"тв {goals['creativity']}"
        )
        mark = " †" if st["collapsed"] else ""
        w = config.EMOTION_RU.get(st.get("weather", ""), "?")[:8]
        lines.append(
            f"{st['name']+mark:<14}{st['alive']:>6}{st['births']:>6}{st['dead']:>8}"
            f"{st['avg_energy']:>7.1f} {w:<10}{st.get('weather_i', 0):>5.2f}"
            f"{st['tribes']:>5}{st['civs']:>4}  {gtxt}"
        )
    sm = mv.summary()
    causes = sm.get("death_causes", {})
    cause_txt = "  ".join(f"{k}={v}" for k, v in causes.items() if v)
    lines.append("")
    lines.append(
        f"всего живых {sm['alive']}   рождений {sm['births']}   смертей {sm['deaths']}   "
        f"Ē={sm.get('avg_energy', 0):.1f}   племён {sm['tribes']}   цив {sm['civs']}   "
        f"туннелей {sm['wormholes']}   феноменов {sm['phenomena']}"
    )
    if cause_txt:
        lines.append(f"причины смертей: {cause_txt}")
    ax.text(0.01, 0.96, "\n".join(lines), va="top", ha="left", family="monospace", fontsize=8, color="#d5deea")


def _draw_log(ax, mv: Multiverse) -> None:
    _panel(ax, "Лог событий  ·  ✦ = emergent")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    recent = mv.log.recent(9)
    if not recent:
        ax.text(0.01, 0.8, "событий пока нет", color="#8b95a8", fontsize=8)
        return
    lines = []
    for ev in recent:
        color = "#f4c95d" if ev.emergent else "#c5cedb"
        lines.append((ev.render(), color))
    y = 0.92
    for text, color in lines:
        ax.text(0.01, y, text, va="top", ha="left", family="monospace", fontsize=7.4, color=color)
        y -= 0.105


def print_console_dashboard(mv: Multiverse) -> None:
    """Текстовый дашборд в консоль — полный снимок на текущем тике."""
    sm = mv.summary()
    field = mv.last_field
    bar = "=" * 88
    print(bar)
    print(f"  ЖИВАЯ МУЛЬТИВСЕЛЕННАЯ GROK   тик {mv.tick}  ({mv.tick} ч)   seed={mv.seed}")
    print(f"  X: {field.source_label}   I={field.intensity:.2f}   доминанта={config.EMOTION_RU[field.dominant()]}")
    print(f"  тренды: {', '.join(field.trending)}   divine={field.divine}")
    print(bar)
    print(f"{'пузырь':<14}{'живы':>6}{'роды':>6}{'см.':>6}{'Ē':>7}{'погода':<12}{'I':>5}{'плем':>6}{'цив':>5}")
    for st in sm["bubbles"]:
        w = config.EMOTION_RU.get(st.get("weather", ""), st.get("weather", "?"))
        print(
            f"{st['name']:<14}{st['alive']:>6}{st['births']:>6}{st['dead']:>6}"
            f"{st['avg_energy']:>7.1f}  {w:<12}{st.get('weather_i', 0):>5.2f}"
            f"{st['tribes']:>6}{st['civs']:>5}"
        )
    print("-" * 88)
    causes = sm.get("death_causes", {})
    cause_txt = ", ".join(f"{k}={v}" for k, v in causes.items() if v) or "нет"
    print(
        f"итого живых={sm['alive']}  рождений={sm['births']}  смертей={sm['deaths']}  "
        f"Ē={sm.get('avg_energy', 0):.1f} (min {sm.get('min_energy', 0):.0f})  "
        f"туннелей={sm['wormholes']}  феноменов={sm['phenomena']}  коллапсов={sm['collapsed']}"
    )
    print(f"причины смертей: {cause_txt}")
    if sm.get("local_weather"):
        mosaic = sm.get("weather_mosaic") or {}
        bits = [f"{n}:{config.EMOTION_RU.get(v['dom'], v['dom'])}" for n, v in mosaic.items()]
        print(f"локальные ленты (разброс {sm.get('weather_divergence', 0):.2f}): {', '.join(bits)}")
    print("-" * 88)
    print("последние события:")
    for ev in mv.log.recent(14):
        print(" ", ev.render())
    if mv.detector.seen:
        print("-" * 88)
        print("emergent-феномены:")
        for rec in mv.detector.seen.values():
            print(f"  ✦ {rec.name}: {rec.detail}  (первый t={rec.first_tick}, раз={rec.count})")
    print(bar)
