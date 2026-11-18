import asyncio

import pytest

from batch_lane import Batcher, BatchFailed, Limits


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


def test_foreign_loop_cannot_close_admission_on_the_owner():
    async def scenario():
        async def run(batch):
            return batch.values

        async with Batcher(run, Limits(max_batch_size=1)) as engine:
            with pytest.raises(RuntimeError, match="owning event loop"):
                await asyncio.to_thread(asyncio.run, engine.close())
            assert await engine.submit(42, shape="k", tokens=1) == 42

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "eager", [False, True] if hasattr(asyncio, "eager_task_factory") else [False]
)
@pytest.mark.parametrize("via", ["direct", "gather", "task"])
def test_backend_cannot_wait_for_its_own_shutdown(eager, via):
    async def scenario():
        if eager:
            asyncio.get_running_loop().set_task_factory(asyncio.eager_task_factory)

        async def run(batch):
            if batch.values == ("first",):
                # A timeout here means that shutdown tried to wait for its own caller.
                async with asyncio.timeout(1):
                    if via == "gather":
                        await asyncio.gather(engine.close())
                    elif via == "task":
                        await asyncio.create_task(engine.close())
                    else:
                        await engine.close()
            return batch.values

        async with Batcher(run, Limits(max_batch_size=1)) as engine:
            with pytest.raises(BatchFailed) as failure:
                await engine.submit("first", shape="k", tokens=1)
            assert isinstance(failure.value.__cause__, RuntimeError)
            assert "own batcher" in str(failure.value.__cause__)
            assert await engine.submit("next", shape="k", tokens=1) == "next"
        assert engine.snapshot().outstanding == engine.snapshot().active_batches == 0

    asyncio.run(scenario())


def test_backend_can_drain_a_different_engine():
    async def scenario():
        async def echo(batch):
            return batch.values

        async def run(batch):
            await asyncio.gather(other.close())
            return batch.values

        async with Batcher(echo, Limits(max_wait_s=300)) as other:
            queued = other.submit("other", shape="k", tokens=1)
            async with Batcher(run, Limits(max_batch_size=1)) as engine:
                assert await engine.submit("first", shape="k", tokens=1) == "first"
                assert queued.result() == "other"

    asyncio.run(asyncio.wait_for(scenario(), timeout=2))


@pytest.mark.parametrize("inherited", [False, True])
def test_manager_can_close_during_a_later_batch_even_with_an_old_worker_context(inherited):
    async def scenario():
        started, closing, release = asyncio.Event(), asyncio.Event(), asyncio.Event()
        first_worker = manager = None

        async def shutdown():
            await started.wait()
            closing.set()
            await engine.close()

        async def run(batch):
            nonlocal first_worker, manager
            if batch.values == ("first",):
                # Keep the completed task reachable while its child tries to close.
                first_worker = asyncio.current_task()
                if inherited:
                    manager = asyncio.create_task(shutdown())
            else:
                started.set()
                await release.wait()
            return batch.values

        async with Batcher(run, Limits(max_batch_size=1)) as engine:
            if not inherited:
                manager = asyncio.create_task(shutdown())
            assert await engine.submit("first", shape="k", tokens=1) == "first"
            assert first_worker.done()
            second = engine.submit("second", shape="k", tokens=1)
            try:
                await closing.wait()
                assert not manager.done()
                with pytest.raises(RuntimeError):
                    engine.submit("closed", shape="k", tokens=1)
            finally:
                release.set()
            await manager
            assert second.result() == "second"

    asyncio.run(asyncio.wait_for(scenario(), timeout=2))
