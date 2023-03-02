"""A synchronous queue policy. No asyncio objects, threads or blocking sleeps."""

from collections import deque
from collections.abc import Callable, Hashable
from dataclasses import dataclass
from itertools import count
from time import monotonic
from typing import Generic, TypeVar

from .limits import Limits

T = TypeVar("T")


class QueueFull(RuntimeError):
    """The pending limit was reached before accepting a request."""


@dataclass(frozen=True, slots=True)
class Row(Generic[T]):
    id: int
    value: T
    shape: Hashable
    tokens: int
    entered: float


class Planner(Generic[T]):
    def __init__(self, limits: Limits = Limits(), *, clock: Callable[[], float] = monotonic):
        self.limits = limits
        self.clock = clock
        self._rows: dict[Hashable, deque[Row[T]]] = {}
        self._owners: dict[int, Hashable] = {}
        self._ids = count(1)

    def __len__(self) -> int:
        return len(self._owners)

    def depths(self) -> dict[Hashable, int]:
        return {shape: len(queue) for shape, queue in self._rows.items()}

    def put(self, value: T, *, shape: Hashable, tokens: int) -> Row[T]:
        if type(tokens) is not int or not 1 <= tokens <= self.limits.max_padded_tokens:
            raise ValueError("tokens must be a positive count within the batch budget")
        if len(self) >= self.limits.max_pending:
            raise QueueFull("Pending request limit reached")
        row = Row(next(self._ids), value, shape, tokens, self.clock())
        self._rows.setdefault(shape, deque()).append(row)
        self._owners[row.id] = shape
        return row
