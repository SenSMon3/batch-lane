import asyncio

import pytest

from batch_lane import Batcher, Limits


async def double(batch):
    return [value * 2 for value in batch.values]


def test_one_future_per_input_keeps_order_when_batches_run_in_another_order():
    async def scenario():
        calls = []

        async def backend(batch):
            calls.append(batch.values)
            return await double(batch)

        async with Batcher(backend, Limits(max_batch_size=2, max_wait_s=10)) as engine:
            pending = [engine.submit(i, shape=key, tokens=1) for i, key in enumerate("abb")]
            await asyncio.wait_for(pending[2], timeout=1)
            assert not pending[0].done()
        assert calls == [(1, 2), (0,)]
        assert await asyncio.gather(*pending) == [0, 2, 4]

    asyncio.run(scenario())


def test_partial_queue_wakes_without_a_new_arrival():
    async def scenario():
        async with Batcher(double) as engine:
            future = engine.submit(4, shape="x", tokens=1)
            assert await asyncio.wait_for(future, 1) == 8

    asyncio.run(scenario())


def test_closed_context_rejects_new_work():
    async def scenario():
        engine = Batcher(double)
        with pytest.raises(RuntimeError):
            engine.submit(0, shape="x", tokens=1)
        async with engine:
            result = engine.submit(2, shape="x", tokens=1)
        assert result.result() == 4
        with pytest.raises(RuntimeError):
            engine.submit(1, shape="x", tokens=1)
        with pytest.raises(RuntimeError):
            async with engine:
                pass

    asyncio.run(scenario())
