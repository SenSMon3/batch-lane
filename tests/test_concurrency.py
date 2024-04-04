import asyncio

from batch_lane import Batcher, Limits


def test_cancelling_active_rows_does_not_overbook_the_backend():
    async def scenario():
        busy = 0
        peak = 0
        full, release = asyncio.Event(), asyncio.Event()
        started = []

        async def run(batch):
            nonlocal busy, peak
            started.append(batch.values)
            busy += 1
            peak = max(peak, busy)
            if busy == 2:
                full.set()
            await release.wait()
            busy -= 1
            return batch.values

        limits = Limits(max_batch_size=1, max_concurrent_batches=2)
        async with Batcher(run, limits) as engine:
            futures = [engine.submit(i, shape="key", tokens=1) for i in range(6)]
            await full.wait()
            futures[0].cancel()
            futures[1].cancel()
            await asyncio.sleep(0)
            before = engine.snapshot()
            release.set()
            assert before.active_batches == 2 and before.pending == 4
        assert peak == 2 and busy == 0
        assert len(started) == 6
        assert await asyncio.gather(*futures[2:]) == list(range(2, 6))
        assert engine.snapshot().outstanding == 0

    asyncio.run(asyncio.wait_for(scenario(), timeout=2))


def test_shared_shutdown_flushes_partial_batches_exactly_once():
    async def scenario():
        async def run(batch):
            return batch.values

        async with Batcher(run, Limits(max_wait_s=300)) as engine:
            result = engine.submit(42, shape="k", tokens=1)
            await asyncio.gather(engine.close(), engine.close())
            assert result.result() == 42
            assert engine.snapshot().batches == 1

    asyncio.run(asyncio.wait_for(scenario(), timeout=1))
