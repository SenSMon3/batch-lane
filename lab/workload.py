"""Fixed inputs and arrival schedules shared across all compared policies."""

import math
import random
from dataclasses import dataclass

from batch_lane import Limits

from .rows import Features

SEED = 417


@dataclass(frozen=True)
class Load:
    name: str
    count: int
    wave: int
    interval_ms: float

    def offsets(self) -> list[float]:
        return [(i // self.wave) * self.interval_ms for i in range(self.count)]


@dataclass(frozen=True)
class Policy:
    name: str
    size: int
    wait_ms: float

    def limits(self, count: int) -> Limits:
        return Limits(
            max_batch_size=self.size,
            max_padded_tokens=1024,
            max_pending=count,
            max_wait_s=self.wait_ms / 1000,
        )


LOADS = (Load("burst", 192, 192, 0), Load("waves", 60, 3, 3))
POLICIES = (
    Policy("single", 1, 0),
    Policy("immediate", 16, 0),
    Policy("window", 16, 8),
)


def features(count: int) -> list[Features]:
    rng = random.Random(SEED)
    return [[rng.uniform(-2, 2) for _ in range(rng.randint(8, 64))] for _ in range(count)]


def percentile(values: list[float], p: float) -> float:
    """Nearest rank, including the slowest row for p=1."""
    if not values or not 0 < p <= 1:
        raise ValueError("Supply observations and 0 < p <= 1")
    return sorted(values)[math.ceil(len(values) * p) - 1]
