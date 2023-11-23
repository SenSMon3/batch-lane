import asyncio

import pytest
from manual import ManualClock
from test_runtime import double

from batch_lane import Batcher, DeadlineExceeded, Limits


def test_exact_wait_boundary_with_zero_wall_clock_delays():
    async def scenario():
        clock = ManualClock()
        async with Batcher(double, Limits(max_wait_s=10), clock=clock) as engine:
            future = engine.submit(9, shape=1, tokens=4)
            await asyncio.sleep(0)
            clock.advance(9.9)
            await asyncio.sleep(0)
            assert not future.done()
            clock.advance(10)
            assert await asyncio.wait_for(future, 1) == 18

    asyncio.run(scenario())


def test_deadlines_run_even_when_all_execution_slots_are_busy():
    async def scenario():
        clock = ManualClock()
        started, release = asyncio.Event(), asyncio.Event()
        calls = []

        async def backend(batch):
            calls.append(batch.values)
            started.set()
            await release.wait()
            return batch.values

        async with Batcher(backend, Limits(max_batch_size=2), clock=clock) as engine:
            active = engine.submit(1, shape="a", tokens=1, deadline=5)
            sibling = engine.submit(2, shape="a", tokens=1)
            await started.wait()
            waiting = engine.submit(3, shape="b", tokens=1, deadline=3)
            clock.advance(5)
            release.set()
            for future in (active, waiting):
                with pytest.raises(DeadlineExceeded):
                    await future
            assert await sibling == 2
        assert calls == [(1, 2)]

    asyncio.run(scenario())


def test_late_result_is_rejected_even_before_timer_callback_runs():
    async def scenario():
        clock = ManualClock()

        async def backend(batch):
            clock.now = 6
            return batch.values

        async with Batcher(backend, Limits(max_batch_size=1), clock=clock) as engine:
            with pytest.raises(DeadlineExceeded):
                await engine.submit(1, shape="x", tokens=1, deadline=5)

    asyncio.run(scenario())
