"""
Дискретная 2D-физика пузыря.

Законы:
  - масса и импульс;
  - гравитация обратного квадрата с softening;
  - жёсткий потолок скорости (аналог c);
  - энтропия как фоновый «износ» энергии и порядка;
  - мягкая граница пузыря.

Все константы (G, c, радиус, энтропия) могут временно меняться
под действием эмоционального поля.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Iterable, List, Sequence, Tuple

import numpy as np

import config


Vec = np.ndarray


def clamp(value: float, lo: float, hi: float) -> float:
    return lo if value < lo else hi if value > hi else value


def soft_inv_sq(dx: float, dy: float, softening: float = config.SOFTENING) -> Tuple[float, float, float]:
    """Единичное направление и 1/(r^2 + ε). Возвращает (fx, fy, r)."""
    r2 = dx * dx + dy * dy + softening * softening
    r = math.sqrt(r2)
    inv = 1.0 / r2
    return dx / r * inv, dy / r * inv, r


@dataclass
class TempLaw:
    """Временный закон физики, порождённый удивлением или божественным событием."""

    name: str
    ttl: int
    g_mul: float = 1.0
    c_mul: float = 1.0
    entropy_mul: float = 1.0
    repulsion: float = 0.0
    description: str = ""

    def tick(self) -> bool:
        self.ttl -= 1
        return self.ttl > 0

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "ttl": self.ttl,
            "g_mul": self.g_mul,
            "c_mul": self.c_mul,
            "entropy_mul": self.entropy_mul,
            "repulsion": self.repulsion,
            "description": self.description,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "TempLaw":
        return cls(**data)


@dataclass
class Particle:
    """Лёгкая «пылинка», которую может породить удивление."""

    x: float
    y: float
    vx: float
    vy: float
    energy: float
    ttl: int
    kind: str = "spark"

    def to_dict(self) -> dict:
        return {
            "x": self.x,
            "y": self.y,
            "vx": self.vx,
            "vy": self.vy,
            "energy": self.energy,
            "ttl": self.ttl,
            "kind": self.kind,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Particle":
        return cls(**data)


@dataclass
class PhysicsState:
    """Текущие эффективные константы одного пузыря."""

    g: float = config.BASE_G
    c: float = config.BASE_C
    radius: float = config.BASE_RADIUS
    entropy: float = config.BASE_ENTROPY
    expansion: float = 0.0          # >0 расширение, <0 сжатие
    chaos: float = 0.0              # амплитуда случайных толчков
    dark_energy: float = 0.0        # дополнительное сжатие к центру
    repulsion_field: float = 0.0    # глобальное отталкивание агентов
    energy_bias: float = 0.0        # добавка к доходу энергии
    temp_laws: List[TempLaw] = field(default_factory=list)

    def effective_g(self) -> float:
        mul = 1.0
        for law in self.temp_laws:
            mul *= law.g_mul
        return self.g * mul

    def effective_c(self) -> float:
        mul = 1.0
        for law in self.temp_laws:
            mul *= law.c_mul
        return max(0.35, self.c * mul)

    def effective_entropy(self) -> float:
        mul = 1.0
        for law in self.temp_laws:
            mul *= law.entropy_mul
        return clamp(self.entropy * mul, 0.0, config.MAX_ENTROPY)

    def extra_repulsion(self) -> float:
        return self.repulsion_field + sum(law.repulsion for law in self.temp_laws)

    def to_dict(self) -> dict:
        return {
            "g": self.g,
            "c": self.c,
            "radius": self.radius,
            "entropy": self.entropy,
            "expansion": self.expansion,
            "chaos": self.chaos,
            "dark_energy": self.dark_energy,
            "repulsion_field": self.repulsion_field,
            "energy_bias": self.energy_bias,
            "temp_laws": [law.to_dict() for law in self.temp_laws],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "PhysicsState":
        laws = [TempLaw.from_dict(item) for item in data.get("temp_laws", [])]
        payload = dict(data)
        payload["temp_laws"] = laws
        return cls(**payload)


class Integrator:
    """Один шаг ньютоновской интеграции для набора массивных тел."""

    @staticmethod
    def gravity_accelerations(
        xs: Sequence[float],
        ys: Sequence[float],
        masses: Sequence[float],
        g: float,
    ) -> Tuple[np.ndarray, np.ndarray]:
        n = len(xs)
        ax = np.zeros(n, dtype=float)
        ay = np.zeros(n, dtype=float)
        if n < 2 or g == 0.0:
            return ax, ay

        for i in range(n):
            for j in range(i + 1, n):
                dx = xs[j] - xs[i]
                dy = ys[j] - ys[i]
                fx, fy, _ = soft_inv_sq(dx, dy)
                force = g * masses[i] * masses[j]
                fx *= force
                fy *= force
                mag = math.hypot(fx, fy)
                if mag > config.PAIRWISE_GRAVITY_CAP:
                    scale = config.PAIRWISE_GRAVITY_CAP / mag
                    fx *= scale
                    fy *= scale
                ax[i] += fx / masses[i]
                ay[i] += fy / masses[i]
                ax[j] -= fx / masses[j]
                ay[j] -= fy / masses[j]
        return ax, ay

    @staticmethod
    def limit_speed(vx: float, vy: float, c: float) -> Tuple[float, float]:
        speed = math.hypot(vx, vy)
        if speed > c and speed > 1e-12:
            scale = c / speed
            return vx * scale, vy * scale
        return vx, vy

    @staticmethod
    def apply_boundary(x: float, y: float, vx: float, vy: float, radius: float) -> Tuple[float, float, float, float]:
        r = math.hypot(x, y)
        if r <= radius or r < 1e-9:
            return x, y, vx, vy
        # Мягкое возвращение + небольшое гашение.
        nx, ny = x / r, y / r
        overflow = r - radius
        pull = config.BOUNDARY_STIFFNESS * overflow
        vx -= nx * pull
        vy -= ny * pull
        # Не выпускаем тело далеко за край.
        if overflow > radius * 0.15:
            x = nx * radius
            y = ny * radius
            radial_v = vx * nx + vy * ny
            if radial_v > 0:
                vx -= radial_v * nx
                vy -= radial_v * ny
        return x, y, vx, vy


def ambient_energy(physics: PhysicsState) -> float:
    """
    Фон больше не кормит.

    energy_bias (радость минус страх/отвращение) — скромная поправка,
    энтропия всегда налог. В тихую погоду итог отрицательный.
    """
    tax = physics.effective_entropy() * config.ENTROPY_TAX
    return config.BASE_ENERGY_INCOME + physics.energy_bias - tax


def local_overload(ax: float, ay: float) -> float:
    return math.hypot(ax, ay)
