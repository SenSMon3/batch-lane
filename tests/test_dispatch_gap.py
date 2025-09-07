"""Use call_soon ordering to target the gap between planning and worker entry."""

import asyncio

from manual import ManualClock

from batch_lane import Batcher, Limits


def test_worker_cancelled_before_coroutine_entry_settles_its_entire_batch():
    async def scenario():
        calls = []
        clock = ManualClock()
        owner = asyncio.current_task()

        async def backend(batch):
            calls.append(batch.values)
            return batch.values

        # This scenario runs on a private event loop. No other tasks are active.
        def cancel_first_worker():
            [worker] = [task for task in asyncio.all_tasks() if task is not owner]
            worker.cancel()

        async with Batcher(backend, Limits(max_batch_size=2), clock=clock) as engine:
            receipts = [engine.submit(i, shape="a", tokens=1, deadline=9) for i in range(4)]
            asyncio.get_running_loop().call_soon(cancel_first_worker)
        assert all(r.cancelled() for r in receipts[:2])
        assert [r.result() for r in receipts[2:]] == [2, 3]
        assert calls == [(2, 3)]
        clock.advance(10)
        stats = engine.snapshot()
        assert stats.outstanding == stats.active_batches == stats.expired == 0
        assert stats.cancelled == stats.succeeded == 2

    asyncio.run(scenario())
