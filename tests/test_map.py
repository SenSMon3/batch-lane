import asyncio

import pytest
from test_runtime import double

from batch_lane import Batcher, Limits


def test_ordered_map_handles_more_rows_than_queue_capacity():
    async def scenario():
        limits = Limits(max_pending=7, max_batch_size=3, max_wait_s=0)
        async with Batcher(double, limits) as engine:
            result = await engine.map(
                iter(range(100)),
                shape=lambda n: n % 3,
                tokens=lambda n: n + 1,
            )
            assert result == list(range(0, 200, 2))
            assert await engine.map([], shape=str, tokens=int) == []

    asyncio.run(scenario())


def test_map_validation_failure_rolls_back_queued_siblings():
    async def scenario():
        calls = []

        async def run(batch):
            calls.append(batch.values)
            return batch.values

        async with Batcher(run) as engine:
            with pytest.raises(ValueError):
                await engine.map([1, -2, 3], shape=str, tokens=int)
        assert not calls

    asyncio.run(scenario())
