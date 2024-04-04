import asyncio

import pytest
from test_runtime import double

from batch_lane import Batcher, Limits, QueueFull


def test_snapshots_are_independent_and_count_padding_after_cancellation():
    async def scenario():
        async with Batcher(double, Limits(max_pending=3)) as engine:
            rows = [engine.submit(n, shape="a", tokens=n) for n in (1, 8, 3)]
            with pytest.raises(QueueFull):
                engine.submit(4, shape="x", tokens=4)
            before = engine.snapshot()
            rows[1].cancel()
        after = engine.snapshot()
        assert before.outstanding == before.pending == 3
        assert after.outstanding == after.pending == 0
        assert after.succeeded == 2
        assert after.batches == after.cancelled == after.overloaded == 1
        assert after.useful_tokens == 4
        assert after.padded_tokens == 6
        assert after.padding_fraction == pytest.approx(1 / 3)

    asyncio.run(scenario())
