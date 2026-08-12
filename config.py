"""
Глобальные константы симуляции «Живая мультивселенная Grok».

Все базовые физические величины собраны здесь, чтобы эмоции могли
временно их переопределять, не расползаясь по коду.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Масштаб мультивселенной
# ---------------------------------------------------------------------------
NUM_BUBBLES = 7
AGENTS_PER_BUBBLE = 5

BUBBLE_NAMES = (
    "Янтарь",
    "Обсидиан",
    "Туманность",
    "Кварц",
    "Эхо",
    "Пульсар",
    "Зенит",
)

# Лёгкая начальная асимметрия констант, чтобы пузыри не были клонами.
# Множители применяются к G / радиусу / энтропии при рождении пузыря.
BUBBLE_FLAVOR = (
    {"g": 1.00, "radius": 1.00, "entropy": 1.00},
    {"g": 1.15, "radius": 0.92, "entropy": 1.10},
    {"g": 0.85, "radius": 1.12, "entropy": 0.90},
    {"g": 1.05, "radius": 0.98, "entropy": 1.05},
    {"g": 0.95, "radius": 1.08, "entropy": 0.85},
    {"g": 1.25, "radius": 0.88, "entropy": 1.20},
    {"g": 0.80, "radius": 1.18, "entropy": 0.75},
)

# ---------------------------------------------------------------------------
# Время
# ---------------------------------------------------------------------------
# 1 тик = 1 космический час. Данные с X обновляются каждые 15 тиков.
TICKS_PER_X_UPDATE = 15
DEFAULT_TEST_TICKS = 120

# ---------------------------------------------------------------------------
# Базовая 2D-физика
# ---------------------------------------------------------------------------
BASE_G = 0.35                 # гравитационная постоянная
BASE_C = 2.40                 # «скорость света» — жёсткий потолок |v|
BASE_RADIUS = 48.0            # стартовый радиус пузыря
MIN_RADIUS = 18.0
MAX_RADIUS = 90.0
SOFTENING = 1.25              # смягчение 1/r^2 на малых дистанциях
BOUNDARY_STIFFNESS = 0.18     # мягкая стенка на краю пузыря
BASE_ENTROPY = 0.08
ENTROPY_GROWTH = 0.0012       # естественный рост энтропии за тик
MAX_ENTROPY = 1.0
PAIRWISE_GRAVITY_CAP = 2.2    # ограничение силы, чтобы не взрывать интегратор

# ---------------------------------------------------------------------------
# Агенты
# ---------------------------------------------------------------------------
AGENT_MASS = 1.0
AGENT_START_ENERGY_MIN = 80.0
AGENT_START_ENERGY_MAX = 120.0
AGENT_START_ENERGY = 100.0    # якорь / fallback для старых сейвов
AGENT_MAX_ENERGY = 180.0

# Жёсткий дефицит: фон больше не кормит. Без добычи агент тает.
# Одиночка на открытом поле умирает за ~100–130 часов.
# Колодец + племя — слабый плюс. Радость X смягчает, не спасает.
BASE_METABOLISM = 0.52
MOVE_COST = 0.26
IDLE_COST = 0.0
BASE_ENERGY_INCOME = 0.0
ENTROPY_TAX = 0.80
JOY_INCOME_SCALE = 0.85
FEAR_TAX_SCALE = 0.26
DISGUST_TAX_SCALE = 0.22

# Одна природная скважина на пузырь: слабый, но стабильный источник.
# Кто держит место — живёт. Кто бродит — тает.
SPRING_SIP = 0.95
SPRING_RADIUS = 8.5
SPRING_POWER = 1.0

ARTIFACT_SIP = 0.62
ARTIFACT_SIP_RADIUS = 7.2
ARTIFACT_COST = 14.0
ARTIFACT_MIN_ENERGY = 64.0
TRIBE_HUDDLE_BONUS = 0.36
HUNGER_THRESHOLD = 42.0
STARVE_THRESHOLD = 22.0

HUNT_STEAL = 5.4
HUNT_EFFICIENCY = 0.80
HUNT_COST = 0.55
HUNT_RANGE = 2.8

CARCASS_ENERGY = 28.0
CARCASS_TTL = 16
CARCASS_SIP = 4.6
CARCASS_RADIUS = 3.6
MAX_CARCASSES_PER_BUBBLE = 18

REPRODUCE_ENERGY = 94.0
REPRODUCE_COST = 36.0
REPRODUCE_RESERVE = 18.0
CHILD_ENERGY = 42.0
REPRODUCE_DISTANCE = 6.2
MIN_REPRODUCE_AGE = 12
REPRODUCE_COOLDOWN = 16
MAX_AGENTS_PER_BUBBLE = 28
DEATH_ENERGY = 0.0
CRUSH_GRAVITY = 3.4
MEMORY_SIZE = 10
PERSONAL_SPACE = 2.6
HOMOPHILY_RADIUS = 11.0

DEATH_REASONS = ("истощение", "охота", "перегрузка", "разрыв пространства")

GOALS = ("survival", "exploration", "dominance", "creativity")
GOAL_RU = {
    "survival": "выживание",
    "exploration": "исследование",
    "dominance": "доминирование",
    "creativity": "творчество",
}

# ---------------------------------------------------------------------------
# Социальные структуры (детектируются, не скриптятся)
# ---------------------------------------------------------------------------
BOND_DISTANCE = 9.2
BOND_TICKS = 5
TRIBE_MIN_SIZE = 3
TRIBE_STABLE_TICKS = 14
CIV_MIN_SIZE = 4
CIV_MIN_AGE = 28
CIV_NEED_ARTIFACT = True

# Наследственная культура
CULTURE_INHERIT_NOISE = 0.08
CULTURE_TRIBE_WEIGHT = 0.28
CULTURE_ABSORB = 0.10
CULTURE_JOIN_ABSORB = 0.32
CULTURE_RELIC_TTL = 90
CULTURE_RELIC_RADIUS = 9.0
CULTURE_RELIC_ABSORB = 0.14
CULTURE_LANDMARK_LIMIT = 6
CULTURE_MEME_LIMIT = 5
CULTURE_LANDMARK_PULL = 0.09

# ---------------------------------------------------------------------------
# Эмоции → физика
# ---------------------------------------------------------------------------
EMOTIONS = ("joy", "fear", "anger", "surprise", "disgust")
EMOTION_RU = {
    "joy": "радость",
    "fear": "страх",
    "anger": "гнев",
    "surprise": "удивление",
    "disgust": "отвращение",
}

# Локальные ленты: каждый пузырь читает свой срез X.
# False — прежняя глобальная погода на все семь пузырей.
LOCAL_X_WEATHER = True

# Домашняя «линза» пузыря (сдвиг по срезам трендов). Ротация каждый цикл X.
BUBBLE_LENSES = (
    "joy",        # Янтарь
    "anger",      # Обсидиан
    "surprise",   # Туманность
    "divine",     # Кварц
    "mixed",      # Эхо
    "fear",       # Пульсар
    "disgust",    # Зенит
)

# Пороги «сильного всплеска» — открытие туннеля / смена констант.
BURST_THRESHOLD = 0.72
WORMHOLE_MIN_INTENSITY = 0.80
WORMHOLE_DURATION = 10
WORMHOLE_MOUTH_RADIUS = 6.5
MAX_ACTIVE_WORMHOLES = 3

# Вирусные мемы и «божественные» события.
MEME_INFECTION_RADIUS = 8.0
MEME_TTL = 24
DIVINE_KEYWORDS = ("grok", "xai", "мультивселен", "multiverse")

# ---------------------------------------------------------------------------
# Частицы, порождаемые удивлением
# ---------------------------------------------------------------------------
PARTICLE_TTL = 20
MAX_PARTICLES_PER_BUBBLE = 16

# ---------------------------------------------------------------------------
# Случайность
# ---------------------------------------------------------------------------
DEFAULT_SEED = 42

# ---------------------------------------------------------------------------
# Пути
# ---------------------------------------------------------------------------
STATES_DIR = "states"
SNAPSHOTS_DIR = "snapshots"
DASHBOARD_DIR = "snapshots/dashboard"
EVENTS_DIR = "snapshots/events"
