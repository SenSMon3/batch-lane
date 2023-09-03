import asyncio

import pytest

from batch_lane import Batcher, Limits, QueueFull


def test_immediate_cancel_returns_capacity_before_another_loop_turn():
    async def scenario():
        seen = []

        async def run(batch):
            seen.extend(batch.values)
            return batch.values

        async with Batcher(run, Limits(max_pending=1)) as engine:
            first = engine.submit("old", shape=1, tokens=2)
            with pytest.raises(QueueFull):
                engine.submit("excess", shape=1, tokens=2)
            assert first.cancel()
            assert not first.cancel()
            second = engine.submit("new", shape=1, tokens=1)
        assert second.result() == "new"
        assert seen == ["new"]

    asyncio.run(scenario())


def test_active_cancellation_cannot_shift_other_result_positions():
    async def scenario():
        started, release = asyncio.Event(), asyncio.Event()

        async def run(batch):
            started.set()
            await release.wait()
            return batch.values

        async with Batcher(run, Limits(max_batch_size=3)) as engine:
            rows = [engine.submit(i, shape="a", tokens=1) for i in range(3)]
            await started.wait()
            rows[1].cancel()
            release.set()
        assert rows[0].result() == 0 and rows[2].result() == 2
        assert rows[1].cancelled()

    asyncio.run(scenario())
