import asyncio

from manual import ManualClock
from test_runtime import double

from batch_lane import Batcher, Limits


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
