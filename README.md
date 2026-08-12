# Живая мультивселенная Grok

2D-симуляция семи параллельных пузырей, чья физика управляется
эмоциональным фоном X. Агенты эволюционируют без заскриптованных
цивилизаций — мы ищем emergent-феномены.

## Запуск

```bash
pip install -r requirements.txt
python main.py --test          # приёмочный прогон 80 тиков
python main.py                 # интерактивная консоль
python main.py --ticks 50
python main.py --load states/test_final.json
```

## Модули

| файл | роль |
|---|---|
| `config.py` | константы масштаба, физики, эмоций |
| `physics.py` | гравитация 1/r², c, энтропия, временные законы |
| `agents.py` | агенты, цели, размножение, артефакты |
| `emotions.py` | тональность X → силы и константы |
| `x_data.py` | мок X + точка подключения live-поиска |
| `universe.py` | 7 пузырей, червоточины, тик |
| `events.py` | лог и детектор феноменов |
| `visualization.py` | дашборд matplotlib + консоль |
| `persistence.py` | save/load JSON |
| `main.py` | CLI |

## Интерактивные команды

`step`, `run N`, `event KIND [B]`, `add [B] [K]`, `tunnel [A B]`,
`freeze` / `resume`, `speed N`, `save` / `load`, `stats`, `dash`, `log`, `quit`.

## Подключение настоящего X

В `x_data.py` включите `RealXDataSource` через `make_x_source(..., real=True)`
и реализуйте `_fetch_real()` вызовами `x_keyword_search` / `x_semantic_search`.
Пока канал не готов, симуляция всегда падает в качественный мок.
