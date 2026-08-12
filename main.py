"""
Точка входа «Живой мультивселенной Grok».

Режимы:
  python main.py              интерактивная консоль
  python main.py --test       прогон 80 тиков + дашборды (критерий ТЗ §7)
  python main.py --ticks 50   пакетный прогон на N тиков
  python main.py --load FILE  продолжить сохранённое состояние
"""

from __future__ import annotations

import argparse
import os
import sys
import traceback

# Стабильный UTF-8 в консоли Windows.
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

import config
from persistence import list_states, load_state, save_state
from universe import Multiverse
from visualization import print_console_dashboard, render_dashboard


HELP = """
команды
  step [N]             продвинуть на N тиков (по умолчанию 1)
  run N                прогнать N тиков и показать дашборд
  event KIND [B]       создать событие: joy/fear/anger/surprise/disgust/divine/meme
                       B — номер пузыря 0..6
  add [B] [K]          добавить K агентов в пузырь B (по умолчанию 1 в случайный)
  tunnel [A B]         форсировать червоточину между пузырями A и B
  freeze               заморозить время
  resume               снять заморозку
  speed N              установить масштаб 0/1/2/5/10 (для серии step)
  save [FILE]          сохранить состояние
  load FILE            загрузить состояние
  stats                подробная статистика
  dash                 сохранить дашборд-картинку
  log [N]              последние N событий
  help                 эта справка
  quit                 выход
"""


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Живая мультивселенная Grok")
    p.add_argument("--test", action="store_true", help="прогон 80 тиков с отчётом")
    p.add_argument("--ticks", type=int, default=None, help="пакетный прогон N тиков")
    p.add_argument("--seed", type=int, default=config.DEFAULT_SEED)
    p.add_argument("--load", type=str, default=None)
    p.add_argument("--real-x", action="store_true", help="пытаться использовать live X (пока fallback)")
    p.add_argument("--headless", action="store_true", help="не открывать окна matplotlib")
    return p


def main(argv: list | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.headless or args.test:
        os.environ["EDM_HEADLESS"] = "1"

    if args.load:
        mv = load_state(args.load)
        print(f"загружено {args.load} @ тик {mv.tick}")
    else:
        mv = Multiverse(seed=args.seed, real_x=args.real_x)

    if args.test:
        return run_acceptance_test(mv)
    if args.ticks is not None:
        return run_batch(mv, args.ticks)

    return repl(mv)


def run_batch(mv: Multiverse, n: int, dash_every: int = 20) -> int:
    print(f"пакетный прогон {n} тиков со старта t={mv.tick}")
    start = mv.tick
    for i in range(1, n + 1):
        mv.step()
        if i % dash_every == 0 or i == n:
            path = render_dashboard(mv, show=False)
            print(f"  t={mv.tick:04d} живых={mv.summary()['alive']}  дашборд: {path}")
    print_console_dashboard(mv)
    state = save_state(mv)
    print(f"состояние сохранено: {state}")
    return 0


def run_acceptance_test(mv: Multiverse) -> int:
    """
    Обязательный прогон ТЗ: 80 тиков (в диапазоне 50–100),
    полный консольный вывод, дашборды на ключевых кадрах.
    """
    n = config.DEFAULT_TEST_TICKS
    print("=" * 88)
    print("ПРИЁМОЧНЫЙ ПРОГОН  ·  80 космических часов  ·  mock X каждые 15 тиков")
    print("=" * 88)
    print_console_dashboard(mv)
    render_dashboard(mv, path=os.path.join(config.DASHBOARD_DIR, "test_t0000_start.png"))

    checkpoints = {15, 30, 45, 60, 75, n}
    for i in range(1, n + 1):
        mv.step()
        # Каждый тик — краткая строка, чтобы в логе было видно жизнь системы.
        sm = mv.summary()
        field = mv.last_field
        print(
            f"t={mv.tick:03d}  alive={sm['alive']:02d}  birth={sm['births']:02d}  "
            f"death={sm['deaths']:02d}  tribes={sm['tribes']}  civs={sm['civs']}  "
            f"WH={sm['wormholes']}  phen={sm['phenomena']}  "
            f"X={config.EMOTION_RU[field.dominant()]}:{field.intensity:.2f}"
        )
        if i in checkpoints:
            path = render_dashboard(
                mv,
                path=os.path.join(config.DASHBOARD_DIR, f"test_t{mv.tick:04d}.png"),
            )
            print(f"    [кадр] {path}")
            print_console_dashboard(mv)

    print("\n" + "=" * 88)
    print("ИТОГ ПРОГОНА")
    print("=" * 88)
    print_console_dashboard(mv)
    final = render_dashboard(mv, path=os.path.join(config.DASHBOARD_DIR, "test_final.png"))
    state = save_state(mv, os.path.join(config.STATES_DIR, "test_final.json"))
    print(f"финальный дашборд: {final}")
    print(f"финальное состояние: {state}")
    print(f"ключевые моменты: {config.EVENTS_DIR}/")
    _write_test_report(mv)
    return 0


def _write_test_report(mv: Multiverse) -> None:
    os.makedirs(config.SNAPSHOTS_DIR, exist_ok=True)
    path = os.path.join(config.SNAPSHOTS_DIR, "test_report.txt")
    sm = mv.summary()
    lines = [
        "ОТЧЁТ ПРИЁМОЧНОГО ПРОГОНА",
        f"тики: {mv.tick}",
        f"seed: {mv.seed}",
        f"живых: {sm['alive']}  рождений: {sm['births']}  смертей: {sm['deaths']}",
        f"племён: {sm['tribes']}  цивилизаций: {sm['civs']}",
        f"феноменов: {sm['phenomena']}  коллапсов: {sm['collapsed']}",
        "",
        "ПУЗЫРИ",
    ]
    for st in sm["bubbles"]:
        lines.append(
            f"  {st['name']}: живых={st['alive']} роды={st['births']} смерти={st['dead']} "
            f"племена={st['tribes']} цив={st['civs']} арт={st['artifacts']} ген={st['generation_max']}"
        )
    lines.append("")
    lines.append("EMERGENT")
    if mv.detector.seen:
        for rec in mv.detector.seen.values():
            lines.append(f"  ✦ {rec.name}: {rec.detail}")
    else:
        lines.append("  (детектор не зафиксировал устойчивый феномен за этот прогон)")
    lines.append("")
    lines.append("ПОЛНЫЙ ЛОГ")
    for ev in mv.log.events:
        lines.append(ev.render())
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    print(f"текстовый отчёт: {path}")


def repl(mv: Multiverse) -> int:
    print("Живая мультивселенная Grok  ·  интерактивный режим")
    print("введите help для списка команд")
    print_console_dashboard(mv)
    while True:
        try:
            raw = input("edm> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nвыход")
            return 0
        if not raw:
            continue
        parts = raw.split()
        cmd, args = parts[0].lower(), parts[1:]
        try:
            if cmd in {"quit", "exit", "q"}:
                return 0
            if cmd in {"help", "?"}:
                print(HELP)
                continue
            if cmd == "step":
                n = int(args[0]) if args else 1
                repeats = max(1, mv.time_scale) if not mv.frozen else 0
                if mv.frozen:
                    print("время заморожено (resume)")
                    continue
                for _ in range(n * repeats):
                    mv.step()
                print_console_dashboard(mv)
                continue
            if cmd == "run":
                n = int(args[0]) if args else 15
                if mv.frozen:
                    print("время заморожено (resume)")
                    continue
                for _ in range(n):
                    mv.step()
                path = render_dashboard(mv)
                print_console_dashboard(mv)
                print("дашборд:", path)
                continue
            if cmd == "event":
                if not args:
                    print("нужен тип: joy fear anger surprise disgust divine meme")
                    continue
                kind = args[0]
                bid = int(args[1]) if len(args) > 1 else None
                print(mv.create_event(kind, bid))
                continue
            if cmd == "add":
                bid = int(args[0]) if args else int(mv.rng.integers(0, 7))
                k = int(args[1]) if len(args) > 1 else 1
                added = 0
                for _ in range(k):
                    agent = mv.bubbles[bid].add_agent(mv.rng)
                    if agent:
                        added += 1
                        mv.log.add(mv.tick, "spawn", f"оператор добавил {agent.agent_id}", mv.bubbles[bid].name)
                print(f"добавлено {added} агентов в {mv.bubbles[bid].name}")
                continue
            if cmd == "tunnel":
                if len(args) >= 2:
                    wh = mv.maybe_open_wormhole(1.0, reason="приказ оператора", a=int(args[0]), b=int(args[1]))
                else:
                    wh = mv.maybe_open_wormhole(1.0, reason="приказ оператора")
                print("туннель открыт" if wh else "не удалось открыть туннель")
                continue
            if cmd == "freeze":
                mv.frozen = True
                print("время заморожено")
                continue
            if cmd == "resume":
                mv.frozen = False
                print("время снова идёт")
                continue
            if cmd == "speed":
                if not args:
                    print("текущая скорость", mv.time_scale)
                    continue
                mv.time_scale = int(args[0])
                print("скорость =", mv.time_scale)
                continue
            if cmd == "save":
                path = save_state(mv, args[0] if args else None)
                print("сохранено:", path)
                continue
            if cmd == "load":
                if not args:
                    print("файлы:", ", ".join(list_states()) or "(пусто)")
                    continue
                mv = load_state(args[0])
                print(f"загружено @ тик {mv.tick}")
                print_console_dashboard(mv)
                continue
            if cmd == "stats":
                _print_detailed_stats(mv)
                continue
            if cmd == "dash":
                path = render_dashboard(mv)
                print("дашборд:", path)
                continue
            if cmd == "log":
                n = int(args[0]) if args else 20
                for ev in mv.log.recent(n):
                    print(ev.render())
                continue
            print("неизвестная команда, help — справка")
        except Exception as exc:
            print("ошибка:", exc)
            traceback.print_exc()


def _print_detailed_stats(mv: Multiverse) -> None:
    print_console_dashboard(mv)
    print("\nдетализация агентов:")
    for bubble in mv.bubbles:
        print(f"\n  === {bubble.name} ===")
        for agent in bubble.agents:
            flag = "●" if agent.alive else "○"
            meme = f" мем={agent.infected_meme}" if agent.infected_meme else ""
            tribe = f" племя={agent.tribe_id}" if agent.tribe_id else ""
            print(
                f"   {flag} {agent.agent_id} gen{agent.generation} "
                f"{config.GOAL_RU[agent.goal]:<14} "
                f"E={agent.energy:6.1f}  ({agent.x:+5.1f},{agent.y:+5.1f})"
                f"{tribe}{meme}"
            )
            if agent.memory:
                last = agent.memory[-1]
                print(f"        память: {last.kind} — {last.text}")


if __name__ == "__main__":
    sys.exit(main())
