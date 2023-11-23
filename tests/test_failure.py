import asyncio

import pytest

from batch_lane import Batcher, BatchFailed, Limits, Rejected


@pytest.mark.parametrize("failure", [RuntimeError(), asyncio.CancelledError(), [], [1], "12", None])
def test_backend_failures_and_bad_cardinality_do_not_poison_later_batches(failure):
    async def scenario():
        async def run(batch):
            if batch.shape == "good":
                return batch.values
            if isinstance(failure, BaseException):
                raise failure
            return failure

        async with Batcher(run, Limits(max_batch_size=2)) as engine:
            bad = [engine.submit(i, shape="bad", tokens=1) for i in range(2)]
            good = [engine.submit(i, shape="good", tokens=1) for i in range(2)]
        for future in bad:
            with pytest.raises(BatchFailed):
                future.result()
        assert await asyncio.gather(*good) == [0, 1]

    asyncio.run(scenario())


def test_backend_can_report_a_single_failed_row():
    async def scenario():
        async def run(batch):
            return [1, Rejected("invalid feature"), 3]

        async with Batcher(run) as engine:
            futures = [engine.submit(i, shape="a", tokens=1) for i in range(3)]
        assert futures[0].result() == 1 and futures[2].result() == 3
        with pytest.raises(Rejected, match="invalid feature"):
            futures[1].result()

    asyncio.run(scenario())
