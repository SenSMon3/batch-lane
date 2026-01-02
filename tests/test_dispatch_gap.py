"""Use call_soon ordering to target the gap between planning and worker entry."""

import asyncio

import pytest
from manual import ManualClock

from batch_lane import Batcher, DeadlineExceeded, Limits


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
        assert stats.scheduled_batches == 2 and stats.batches == 1
        assert stats.useful_tokens == stats.padded_tokens == 2

    asyncio.run(scenario())


@pytest.mark.parametrize("action", ["cancel", "expire", "late_timer"])
def test_no_model_call_if_every_receipt_is_stale_at_worker_entry(action):
    async def scenario():
        loop = asyncio.get_running_loop()
        clock = ManualClock()
        calls = []

        async def backend(batch):
            calls.append(batch.values)
            return batch.values

        async with Batcher(backend, Limits(max_batch_size=1), clock=clock) as engine:
            row = engine.submit("old", shape="a", tokens=7, deadline=1)
            if action == "cancel":
                loop.call_soon(row.cancel)
            elif action == "expire":
                loop.call_soon(clock.advance, 1)
            else:
                loop.call_soon(setattr, clock, "now", 1)
        assert calls == []
        if action == "cancel":
            assert row.cancelled()
        else:
            assert isinstance(row.exception(), DeadlineExceeded)
        stats = engine.snapshot()
        assert stats.scheduled_batches == 1
        assert stats.outstanding == stats.batches == 0
        assert stats.padded_tokens == stats.useful_tokens == 0

    asyncio.run(scenario())


def test_repack_only_live_rows_before_calling_backend():
    async def scenario():
        clock = ManualClock()
        seen = []

        async def backend(batch):
            seen.append((batch.values, batch.width))
            return [value * 10 for value in batch.values]

        async with Batcher(backend, Limits(max_batch_size=4), clock=clock) as engine:
            rows = [
                engine.submit(i, shape="x", tokens=w, deadline=1 if i == 2 else None)
                for i, w in enumerate((2, 20, 19, 4))
            ]
            loop = asyncio.get_running_loop()
            loop.call_soon(rows[1].cancel)
            loop.call_soon(clock.advance, 1)
        assert seen == [((0, 3), 4)]
        assert rows[1].cancelled() and isinstance(rows[2].exception(), DeadlineExceeded)
        assert rows[0].result() == 0 and rows[3].result() == 30
        stats = engine.snapshot()
        assert stats.outstanding == 0
        assert stats.padded_tokens == 8 and stats.useful_tokens == 6

    asyncio.run(scenario())
