"""An event-loop adapter for the synchronous planning policy."""

import asyncio
from collections.abc import Awaitable, Callable, Hashable, Iterable, Sequence
from contextvars import ContextVar
from dataclasses import replace
from functools import partial
from itertools import islice
from typing import Generic, Self, TypeVar
from weakref import ReferenceType, ref

from .clock import Clock, Timer
from .limits import Limits
from .planner import Batch, DeadlineExceeded, Planner, QueueFull, Row
from .stats import Stats

T = TypeVar("T")
R = TypeVar("R")


class BatchFailed(RuntimeError):
    """The backend failed or returned an invalid batch."""


class Rejected(ValueError):
    """A backend may return this in a single row's position to reject only that row."""


class _Receipt(asyncio.Future[R]):
    """Free queued capacity synchronously, even before done callbacks can run."""

    def __init__(self, on_cancel: Callable[[], None]):
        super().__init__()
        self._on_cancel: Callable[[], None] | None = on_cancel

    def detach(self) -> None:
        self._on_cancel = None

    def cancel(self, msg: object = None) -> bool:
        if not super().cancel(msg):
            return False
        if self._on_cancel is not None:
            self._on_cancel()
        return True


class Batcher(Generic[T, R]):
    """Accept independent requests and return one future per input."""

    def __init__(
        self,
        run: Callable[[Batch[T]], Awaitable[Sequence[R | Rejected]]],
        limits: Limits = Limits(),
        *,
        clock: Clock | None = None,
    ):
        self.run = run
        self._stats = Stats()
        self._clock = clock
        self.limits = limits
        self._planner: Planner[T]
        self._waiting: dict[int, _Receipt[R]] = {}
        self._deadlines: dict[int, Timer] = {}
        self._active: set[asyncio.Task[None]] = set()
        # Child tasks inherit the worker for this engine without keeping it alive.
        self._worker: ContextVar[ReferenceType[asyncio.Task[None]] | None] = ContextVar(
            "batch_lane_worker", default=None
        )
        self._loop: asyncio.AbstractEventLoop | None = None
        self._timer: Timer | None = None
        self._scheduled = False
        self._accepting = False
        self._idle = asyncio.Event()
        self._idle.set()

    async def __aenter__(self) -> Self:
        if self._loop is not None:
            raise RuntimeError("Batcher instances are single use")
        self._loop = asyncio.get_running_loop()
        if self._clock is None:
            self._clock = self._loop
        self._planner = Planner(self.limits, clock=self._clock.time, on_expire=self._expire)
        self._accepting = True
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.close()

    def snapshot(self) -> Stats:
        return replace(
            self._stats,
            pending=len(self._planner) if self._loop else 0,
            active_batches=len(self._active),
        )

    def submit(
        self, value: T, *, shape: Hashable, tokens: int, deadline: float | None = None
    ) -> asyncio.Future[R]:
        if not self._accepting or self._loop is not asyncio.get_running_loop():
            raise RuntimeError("Use the active batcher on its owning event loop")
        assert self._clock is not None
        try:
            row = self._planner.put(value, shape=shape, tokens=tokens, deadline=deadline)
        except QueueFull:
            self._stats.overloaded += 1
            raise
        self._stats.accepted += 1
        future: _Receipt[R] = _Receipt(lambda: self._cancel(row.id))
        self._waiting[row.id] = future
        if deadline is not None:
            self._deadlines[row.id] = self._clock.call_at(deadline, lambda: self._expire(row))
        self._idle.clear()
        self._wake()
        return future

    async def map(
        self,
        values: Iterable[T],
        *,
        shape: Callable[[T], Hashable],
        tokens: Callable[[T], int],
        deadline: float | None = None,
    ) -> list[R]:
        """Return results in input order, admitting one bounded window at a time."""
        iterator = iter(values)
        output: list[R] = []
        while window := list(islice(iterator, self.limits.max_pending)):
            futures: list[asyncio.Future[R]] = []
            try:
                for value in window:
                    futures.append(
                        self.submit(
                            value,
                            shape=shape(value),
                            tokens=tokens(value),
                            deadline=deadline,
                        )
                    )
                output.extend(await asyncio.gather(*futures))
            except BaseException:
                for future in futures:
                    future.cancel()
                raise
        return output

    def _pop(self, row_id: int) -> _Receipt[R] | None:
        timer = self._deadlines.pop(row_id, None)
        if timer is not None:
            timer.cancel()
        future = self._waiting.pop(row_id, None)
        if future is not None:
            future.detach()
        return future

    def _cancel(self, row_id: int) -> None:
        self._stats.cancelled += 1
        self._planner.discard(row_id)
        self._pop(row_id)
        self._wake()

    def _expire(self, row: Row[T]) -> None:
        assert self._clock is not None and row.deadline is not None
        if row.id not in self._waiting:
            return
        if self._clock.time() < row.deadline:
            # Event loops may wake up one timer resolution early.
            self._deadlines[row.id] = self._clock.call_at(row.deadline, lambda: self._expire(row))
            return
        self._planner.discard(row.id)
        future = self._pop(row.id)
        if future is not None and not future.done():
            self._stats.expired += 1
            future.set_exception(DeadlineExceeded("Result deadline elapsed"))
        self._wake()

    def _recipient(self, row: Row[T]) -> _Receipt[R] | None:
        assert self._clock is not None
        if row.deadline is not None and self._clock.time() >= row.deadline:
            self._expire(row)
        return self._pop(row.id)

    def _wake(self) -> None:
        assert self._loop is not None
        if not self._scheduled:
            self._scheduled = True
            self._loop.call_soon(self._pump)

    def _pump(self) -> None:
        assert self._loop is not None
        assert self._clock is not None
        self._scheduled = False
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None
        while len(self._active) < self.limits.max_concurrent_batches:
            batch = self._planner.take(force=not self._accepting)
            if batch is None:
                when = self._planner.next_wake()
                if when is not None:
                    self._timer = self._clock.call_at(when, self._wake)
                break
            self._stats.scheduled_batches += 1
            task = self._loop.create_task(self._execute(batch))
            self._active.add(task)
            task.add_done_callback(partial(self._finished, batch))
        if not self._active and not self._planner:
            self._idle.set()

    def _finished(self, batch: Batch[T], task: asyncio.Task[None]) -> None:
        self._active.remove(task)
        # A task cancelled before its first step cannot enter _execute's exception handler.
        # Keep the batch in this callback so close() cannot leave orphaned receipts.
        if task.cancelled():
            for row in batch.rows:
                receipt = self._waiting.get(row.id)
                if receipt is not None:
                    receipt.cancel("Worker cancelled before execution")
        self._wake()

    async def _execute(self, batch: Batch[T]) -> None:
        # call_soon callbacks can withdraw or expire rows after planning but before entry.
        # Repack once here. Once the backend starts, positions must remain stable.
        assert self._clock is not None
        now = self._clock.time()
        live: list[Row[T]] = []
        for row in batch.rows:
            if row.deadline is not None and now >= row.deadline:
                self._expire(row)
            receipt = self._waiting.get(row.id)
            if receipt is not None and not receipt.done():
                live.append(row)
        if not live:
            return
        if len(live) < len(batch.rows):
            batch = replace(batch, rows=tuple(live))
        self._stats.batches += 1
        self._stats.useful_tokens += batch.useful_tokens
        self._stats.padded_tokens += batch.padded_tokens
        # With eager execution, the backend can start before _pump registers its task.
        worker = asyncio.current_task()
        assert worker is not None
        token = self._worker.set(ref(worker))
        try:
            raw = await self.run(batch)
            if isinstance(raw, bytes | str) or not isinstance(raw, Sequence):
                raise TypeError("Backend must return a sequence of rows")
            result = tuple(raw)
            if len(result) != len(batch.rows):
                raise ValueError("Wrong result count")
        except (Exception, asyncio.CancelledError) as exc:
            self._stats.failed_batches += 1
            for row in batch.rows:
                future = self._recipient(row)
                if future is not None and not future.done():
                    failure = BatchFailed(f"Backend failed with {type(exc).__name__}")
                    failure.__cause__ = exc
                    self._stats.failed += 1
                    future.set_exception(failure)
            return
        finally:
            self._worker.reset(token)
        for row, value in zip(batch.rows, result, strict=True):
            future = self._recipient(row)
            if future is not None and not future.done():
                if isinstance(value, Rejected):
                    self._stats.failed += 1
                    future.set_exception(value)
                else:
                    self._stats.succeeded += 1
                    future.set_result(value)

    async def close(self) -> None:
        """Drain from the owning loop, outside a running backend and its child tasks."""
        if self._loop is None:
            return
        if self._loop is not asyncio.get_running_loop():
            raise RuntimeError("Close the batcher on its owning event loop")
        origin = self._worker.get()
        worker = origin() if origin is not None else None
        if worker is not None and not worker.done():
            raise RuntimeError("A backend cannot wait for its own batcher to close")
        self._accepting = False
        self._wake()
        await self._idle.wait()
