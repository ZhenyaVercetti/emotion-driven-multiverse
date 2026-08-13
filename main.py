"""
Точка входа «Живой мультивселенной Grok».

Режимы:
  python main.py              интерактивная консоль
  python main.py --test       прогон 80 тиков + дашборды (критерий ТЗ §7)
  python main.py --ticks 50   пакетный прогон на N тиков
  python main.py --load FILE  продолжить сохранённое состояние
  python main.py --interactive [--real-x]   карта Pygame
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
    p.add_argument("--test", action="store_true", help="прогон 120 тиков с отчётом")
    p.add_argument("--ticks", type=int, default=None, help="пакетный прогон N тиков")
    p.add_argument("--seed", type=int, default=config.DEFAULT_SEED)
    p.add_argument("--load", type=str, default=None)
    p.add_argument("--real-x", action="store_true", help="живой X: xAI x_search или кэш Grok-инструментов")
    p.add_argument("--probe-x", action="store_true", help="только проверить каналы X, без симуляции")
    p.add_argument("--headless", action="store_true", help="не открывать окна matplotlib")
    p.add_argument("--interactive", action="store_true", help="интерактивная карта Pygame")
    p.add_argument("--interactive-smoke", action="store_true", help="короткий pygame-тест без окна")
    p.add_argument("--demo", action="store_true", help="демо-прогон пульта со скриншотами")
    return p


def main(argv: list | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.headless or args.test:
        os.environ["EDM_HEADLESS"] = "1"

    if args.probe_x:
        from x_data import probe_real_x

        report = probe_real_x()
        print(json_probe(report))
        return 0 if report.get("api_field") or report.get("cache_field") else 2

    if args.load:
        mv = load_state(args.load)
        print(f"загружено {args.load} @ тик {mv.tick}")
    else:
        mv = Multiverse(seed=args.seed, real_x=args.real_x)

    if args.interactive or args.interactive_smoke or args.demo:
        from interactive import run_interactive

        frames = 45 if args.interactive_smoke else 0
        return run_interactive(
            mv,
            headless=args.interactive_smoke or args.demo or args.headless,
            frames=frames,
            demo=args.demo,
        )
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


def json_probe(report: dict) -> str:
    import json as _json

    return _json.dumps(report, ensure_ascii=False, indent=2, default=str)


def run_acceptance_test(mv: Multiverse) -> int:
    """
    Приёмочный прогон. С --real-x: 90 тиков и отчёт snapshots/real_x_report.txt.
    """
    from x_data import RealXDataSource

    live = isinstance(mv.x_source, RealXDataSource)
    local = bool(config.LOCAL_X_WEATHER)
    if live and local:
        n = 105
    elif live:
        n = 90
    else:
        n = config.DEFAULT_TEST_TICKS
    print("=" * 88)
    mode = "ЖИВОЙ X" if live else "mock X"
    weather = "локальные ленты" if local else "глобальная погода"
    print(f"ПРИЁМОЧНЫЙ ПРОГОН  ·  {n} ч  ·  {mode}  ·  {weather} / 15 тиков")
    print("=" * 88)
    print_console_dashboard(mv)
    render_dashboard(mv, path=os.path.join(config.DASHBOARD_DIR, "test_t0000_start.png"))

    checkpoints = {15, 30, 45, 60, 75, 90, 105, n}
    for i in range(1, n + 1):
        mv.step()
        sm = mv.summary()
        field = mv.last_field
        mosaic = ""
        if sm.get("local_weather"):
            bits = [
                f"{st['name'][:3]}={config.EMOTION_RU.get(st.get('weather'), '?')[:3]}"
                for st in sm["bubbles"]
            ]
            mosaic = "  " + ",".join(bits) + f"  Δ={sm.get('weather_divergence', 0):.2f}"
        print(
            f"t={mv.tick:03d}  alive={sm['alive']:02d}  birth={sm['births']:02d}  "
            f"death={sm['deaths']:02d}  Ē={sm['avg_energy']:5.1f}  "
            f"tribes={sm['tribes']}  civs={sm['civs']}  "
            f"WH={sm['wormholes']}  phen={sm['phenomena']}  "
            f"X={config.EMOTION_RU[field.dominant()]}:{field.intensity:.2f}"
            f"{mosaic}"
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
    if live and config.LOCAL_X_WEATHER:
        path = _write_local_weather_report(mv)
        print(f"отчёт локальных лент: {path}")
    elif live:
        path = _write_real_x_report(mv)
        print(f"отчёт живого X: {path}")
    else:
        energy_state = save_state(mv, os.path.join(config.STATES_DIR, "energy_deficit_t0120.json"))
        print(f"снимок дефицита: {energy_state}")
        _write_test_report(mv)
    return 0


def _write_local_weather_report(mv: Multiverse) -> str:
    os.makedirs(config.SNAPSHOTS_DIR, exist_ok=True)
    sm = mv.summary()
    hist = sm.get("x_history") or getattr(mv.x_source, "history", [])
    lines = [
        "ОТЧЁТ ПРОГОНА: ЛОКАЛЬНЫЕ ЭМОЦИОНАЛЬНЫЕ ЛЕНТЫ",
        f"тики: {mv.tick}",
        f"seed: {mv.seed}",
        f"LOCAL_X_WEATHER={config.LOCAL_X_WEATHER}",
        f"канал: {sm.get('x_channel')}",
        f"живых: {sm['alive']}  рождений: {sm['births']}  смертей: {sm['deaths']}",
        f"Ē={sm.get('avg_energy', 0):.1f}  племён={sm['tribes']}  цив={sm['civs']}  "
        f"феноменов={sm['phenomena']}  коллапсов={sm['collapsed']}",
        f"финальный разброс погоды: {sm.get('weather_divergence', 0):.3f}",
        "",
        "КАДРЫ ЛОКАЛЬНЫХ ЛЕНТ",
    ]
    for item in hist:
        lines.append(f"  t={item.get('tick', 0):04d}  канал={item.get('channel')}")
        bubbles = item.get("bubbles") or {}
        for bid in sorted(bubbles, key=lambda x: int(x)):
            b = bubbles[bid]
            emo = b.get("emotions") or {}
            parts = " ".join(f"{k[:3]}={emo.get(k, 0):.2f}" for k in config.EMOTIONS)
            lines.append(
                f"    {b.get('name'):<12} линза={b.get('lens'):<9} "
                f"дом={config.EMOTION_RU.get(b.get('dominant'), b.get('dominant')):<12} "
                f"I={b.get('intensity', 0):.2f}  {parts}  divine={b.get('divine')}  мемы={b.get('memes')}"
            )
    lines.append("")
    lines.append("СТРАТЕГИИ НА ФИНИШЕ")
    for st in sm["bubbles"]:
        goals = st.get("goals") or {}
        gtxt = " ".join(f"{config.GOAL_RU[g]}={goals.get(g, 0)}" for g in config.GOALS)
        lines.append(
            f"  {st['name']}: погода={config.EMOTION_RU.get(st.get('weather'), '?')} "
            f"I={st.get('weather_i', 0):.2f}  живых={st['alive']} цив={st['civs']}  {gtxt}"
        )
    lines.append("")
    lines.append("EMERGENT / PARALLEL / MOSAIC")
    if mv.detector.seen:
        for rec in mv.detector.seen.values():
            lines.append(f"  ✦ t={rec.first_tick:04d} {rec.name}: {rec.detail}")
    else:
        lines.append("  (нет)")
    parallels = [r for r in mv.detector.seen.values() if r.name.startswith("parallel:")]
    lines.append("")
    lines.append(f"параллельных схождений: {len(parallels)}")
    lines.append("")
    lines.append("ВЛИЯНИЕ (x / emotion / wormhole / divine / law)")
    for ev in mv.log.events:
        if ev.kind in {"x", "wormhole", "divine", "civilization", "shatter", "phenomenon", "constant"}:
            lines.append(ev.render())
    lines.append("")
    lines.append("ПОЛНЫЙ ЛОГ")
    for ev in mv.log.events:
        lines.append(ev.render())
    path = os.path.join(config.SNAPSHOTS_DIR, "local_weather_report.txt")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return path


def _write_real_x_report(mv: Multiverse) -> str:
    os.makedirs(config.SNAPSHOTS_DIR, exist_ok=True)
    sm = mv.summary()
    hist = sm.get("x_history") or getattr(mv.x_source, "history", [])
    lines = [
        "ОТЧЁТ ПРОГОНА: ЖИВОЙ X",
        f"тики: {mv.tick}",
        f"seed: {mv.seed}",
        f"канал: {sm.get('x_channel')}",
        f"живых: {sm['alive']}  рождений: {sm['births']}  смертей: {sm['deaths']}",
        f"Ē={sm.get('avg_energy', 0):.1f}  племён={sm['tribes']}  цив={sm['civs']}  "
        f"феноменов={sm['phenomena']}  коллапсов={sm['collapsed']}",
        "",
        "КАДРЫ X (каждые 15 тиков)",
    ]
    for item in hist:
        emo = item.get("emotions") or {}
        parts = " ".join(f"{config.EMOTION_RU.get(k, k)}={emo.get(k, 0):.2f}" for k in config.EMOTIONS)
        lines.append(
            f"  t={item.get('tick', 0):04d}  [{item.get('channel')}]  "
            f"дом={config.EMOTION_RU.get(item.get('dominant'), item.get('dominant'))}  "
            f"I={item.get('intensity', 0):.2f}  divine={item.get('divine')}  "
            f"мемы={item.get('memes')}  тренды={item.get('trending')}"
        )
        lines.append(f"           {parts}")
        lines.append(f"           {item.get('label')}")
        if item.get("error"):
            lines.append(f"           ошибка: {item['error']}")
    lines.append("")
    lines.append("ВЛИЯНИЕ НА ФИЗИКУ И АГЕНТОВ")
    for ev in mv.log.events:
        if ev.kind in {"x", "emotion", "law", "divine", "constant", "wormhole", "meme"}:
            lines.append(ev.render())
    lines.append("")
    lines.append("EMERGENT / PARALLEL")
    parallels = [rec for rec in mv.detector.seen.values() if rec.name.startswith("parallel:")]
    if parallels:
        for rec in parallels:
            lines.append(f"  ✦ t={rec.first_tick:04d} {rec.name}: {rec.detail}")
    else:
        lines.append("  параллельных схождений за этот прогон не зафиксировано")
    if mv.detector.seen:
        lines.append("")
        for rec in mv.detector.seen.values():
            lines.append(f"  ✦ t={rec.first_tick:04d} {rec.name}: {rec.detail}")
    lines.append("")
    lines.append("ПУЗЫРИ")
    for st in sm["bubbles"]:
        lines.append(
            f"  {st['name']}: живых={st['alive']} роды={st['births']} смерти={st['dead']} "
            f"Ē={st['avg_energy']:.1f} плем={st['tribes']} цив={st['civs']}"
        )
    lines.append("")
    lines.append("ПОЛНЫЙ ЛОГ")
    for ev in mv.log.events:
        lines.append(ev.render())
    path = os.path.join(config.SNAPSHOTS_DIR, "real_x_report.txt")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return path


def _write_test_report(mv: Multiverse) -> None:
    os.makedirs(config.SNAPSHOTS_DIR, exist_ok=True)
    sm = mv.summary()
    causes = sm.get("death_causes", {})
    cause_txt = ", ".join(f"{k}={v}" for k, v in causes.items() if v) or "нет"
    lines = [
        "ОТЧЁТ ПРОГОНА: ЖЁСТКИЙ ДЕФИЦИТ ЭНЕРГИИ И СМЕРТЬ",
        f"тики: {mv.tick}",
        f"seed: {mv.seed}",
        f"живых: {sm['alive']}  рождений: {sm['births']}  смертей: {sm['deaths']}",
        f"средняя энергия: {sm.get('avg_energy', 0):.1f}  минимум: {sm.get('min_energy', 0):.1f}",
        f"племён: {sm['tribes']}  цивилизаций: {sm['civs']}  коллапсов: {sm['collapsed']}",
        f"феноменов: {sm['phenomena']}  туш на поле: {sm.get('carcasses', 0)}",
        f"причины смертей: {cause_txt}",
        "",
        "СРАВНЕНИЕ С ПРОГОНОМ БЕЗ ДЕФИЦИТА (80 тиков, seed=42)",
        "  было: живых=43  рождений=8  смертей=0  племён=4  цив=0  феноменов=10  Ē≈110–144",
        f"  стало: живых={sm['alive']}  рождений={sm['births']}  смертей={sm['deaths']}  "
        f"племён={sm['tribes']}  цив={sm['civs']}  феноменов={sm['phenomena']}  "
        f"Ē={sm.get('avg_energy', 0):.1f}",
        "  параллельное доминирование в том прогоне: да (Туманность + Пульсар, t=69)",
        "",
        "ПУЗЫРИ",
    ]
    for st in sm["bubbles"]:
        local_causes = ", ".join(f"{k}={v}" for k, v in st.get("death_causes", {}).items() if v) or "—"
        lines.append(
            f"  {st['name']}: живых={st['alive']} роды={st['births']} смерти={st['dead']} "
            f"Ē={st['avg_energy']:.1f} плем={st['tribes']} цив={st['civs']} "
            f"арт={st['artifacts']} туш={st.get('carcasses', 0)} ген={st['generation_max']} "
            f"[{local_causes}]"
        )
    lines.append("")
    lines.append("EMERGENT")
    if mv.detector.seen:
        for rec in mv.detector.seen.values():
            lines.append(f"  ✦ t={rec.first_tick:04d} {rec.name}: {rec.detail}")
    else:
        lines.append("  (детектор не зафиксировал устойчивый феномен за этот прогон)")
    lines.append("")
    lines.append("КЛЮЧЕВЫЕ СМЕРТИ / РАСПАДЫ")
    key_kinds = {"death", "shatter", "collapse", "civilization", "phenomenon", "birth", "wormhole"}
    for ev in mv.log.events:
        if ev.kind in key_kinds or ev.emergent:
            lines.append(ev.render())
    lines.append("")
    lines.append("ПОЛНЫЙ ЛОГ")
    for ev in mv.log.events:
        lines.append(ev.render())
    text = "\n".join(lines) + "\n"
    for name in ("test_report.txt", "energy_deficit_report.txt"):
        path = os.path.join(config.SNAPSHOTS_DIR, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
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
