"""A synchronous queue policy. No asyncio objects, threads or blocking sleeps."""

import math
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


class DeadlineExceeded(TimeoutError):
    """A request expired while waiting for a batch or a result."""


@dataclass(frozen=True, slots=True)
class Row(Generic[T]):
    id: int
    value: T
    shape: Hashable
    tokens: int
    entered: float
    deadline: float | None


@dataclass(frozen=True, slots=True)
class Batch(Generic[T]):
    rows: tuple[Row[T], ...]
    reason: str
    started: float

    @property
    def shape(self) -> Hashable:
        return self.rows[0].shape

    @property
    def values(self) -> tuple[T, ...]:
        return tuple(row.value for row in self.rows)

    @property
    def width(self) -> int:
        return max(row.tokens for row in self.rows)

    @property
    def padded_tokens(self) -> int:
        return len(self.rows) * self.width

    @property
    def useful_tokens(self) -> int:
        return sum(row.tokens for row in self.rows)


def fit(rows: deque[Row[T]], limits: Limits) -> tuple[int, str | None]:
    """Find the largest FIFO prefix that fits after padding every row to the same width."""
    width = 0
    for index, row in enumerate(rows, start=1):
        width = max(width, row.tokens)
        if width * index > limits.max_padded_tokens:
            return index - 1, "tokens"
        if index == limits.max_batch_size:
            return index, "size"
        if width * (index + 1) > limits.max_padded_tokens:
            return index, "tokens"
    return len(rows), None


class Planner(Generic[T]):
    def __init__(
        self,
        limits: Limits = Limits(),
        *,
        clock: Callable[[], float] = monotonic,
        on_expire: Callable[[Row[T]], None] | None = None,
    ):
        self.limits = limits
        self.clock = clock
        self.on_expire = on_expire
        self._deadlines: dict[int, float] = {}
        self._rows: dict[Hashable, deque[Row[T]]] = {}
        self._owners: dict[int, Hashable] = {}
        self._ids = count(1)

    def __len__(self) -> int:
        return len(self._owners)

    def depths(self) -> dict[Hashable, int]:
        return {shape: len(queue) for shape, queue in self._rows.items()}

    def put(
        self, value: T, *, shape: Hashable, tokens: int, deadline: float | None = None
    ) -> Row[T]:
        if type(tokens) is not int or not 1 <= tokens <= self.limits.max_padded_tokens:
            raise ValueError("tokens must be a positive count within the batch budget")
        now = self.clock()
        if deadline is not None:
            if type(deadline) not in (int, float) or not math.isfinite(deadline):
                raise ValueError("deadline must be finite")
            if deadline <= now:
                raise DeadlineExceeded("Deadline passed before admission")
        if len(self) >= self.limits.max_pending:
            self.expire(now)
        if len(self) >= self.limits.max_pending:
            raise QueueFull("Pending request limit reached")
        row = Row(next(self._ids), value, shape, tokens, now, deadline)
        self._rows.setdefault(shape, deque()).append(row)
        self._owners[row.id] = shape
        if deadline is not None:
            self._deadlines[row.id] = deadline
        return row

    def expire(self, now: float) -> list[Row[T]]:
        due = [key for key, deadline in self._deadlines.items() if deadline <= now]
        expired = [row for key in due if (row := self.discard(key)) is not None]
        if self.on_expire is not None:
            for row in expired:
                self.on_expire(row)
        return expired

    def discard(self, row_id: int) -> Row[T] | None:
        """Cancel a queued row without touching active batches or comparing payloads."""
        if row_id not in self._owners:
            return None
        shape = self._owners.pop(row_id)
        self._deadlines.pop(row_id, None)
        queue = self._rows[shape]
        for index, row in enumerate(queue):
            if row.id == row_id:
                del queue[index]
                if not queue:
                    del self._rows[shape]
                return row
        raise AssertionError("Queue index out of sync")

    def next_wake(self) -> float | None:
        """Earliest time to revisit a partially filled queue after draining ready work."""
        times = [queue[0].entered + self.limits.max_wait_s for queue in self._rows.values()]
        times.extend(d - self.limits.deadline_margin_s for d in self._deadlines.values())
        return min(times, default=None)

    def take(self, *, force: bool = False) -> Batch[T] | None:
        now = self.clock()
        if self._deadlines:
            self.expire(now)
        for shape, queue in self._rows.items():
            length, reason = fit(queue, self.limits)
            if (
                reason is None
                and self._deadlines
                and any(
                    row.deadline is not None and row.deadline - self.limits.deadline_margin_s <= now
                    for row in queue
                )
            ):
                reason = "deadline"
            if reason is None and now >= queue[0].entered + self.limits.max_wait_s:
                reason = "wait"
            if reason is None and not force:
                continue
            rows = tuple(queue.popleft() for _ in range(length))
            for row in rows:
                del self._owners[row.id]
                self._deadlines.pop(row.id, None)
            # Dict insertion order is the ready ring. One dispatch moves this key to the back.
            del self._rows[shape]
            if queue:
                self._rows[shape] = queue
            return Batch(rows, reason or "drain", now)
        return None
