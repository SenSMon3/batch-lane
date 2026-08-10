"""Check which interrupted rows reach ONNX after the first batch dispatches."""

import asyncio
import json
from dataclasses import asdict

from batch_lane import Batcher, DeadlineExceeded, Limits
from lab.rows import backend, reference


async def run():
    loop = asyncio.get_running_loop()
    calls, cpu = [], backend()
    started, release = asyncio.Event(), asyncio.Event()
    cancelled = {1, 5, 8, 11, 17, 20}
    deadlines = {2, 10, 16}
    data = [[i + 0.25, 0.5, -1.0, 1.25] for i in range(24)]

    async def compute(batch):
        ids = [int(row[0]) for row in batch.values]
        calls.append(ids)
        if len(calls) == 1:
            started.set()
            await asyncio.wait_for(release.wait(), 5)
        return await cpu(batch)

    limits = Limits(max_batch_size=8, max_wait_s=0, max_concurrent_batches=1)
    async with Batcher(compute, limits) as engine:
        end = loop.time() + 0.3
        rows = [
            engine.submit(data[i], shape="rms", tokens=4, deadline=end if i in deadlines else None)
            for i in range(len(data))
        ]
        try:
            await asyncio.wait_for(started.wait(), timeout=2)
            assert calls == [list(range(8))]
            for i in cancelled:
                if not rows[i].cancel():
                    raise AssertionError(f"Row {i} completed before cancellation")
            timed_out = await asyncio.wait_for(
                asyncio.gather(*(rows[i] for i in deadlines), return_exceptions=True), 2
            )
            assert all(isinstance(result, DeadlineExceeded) for result in timed_out)
        finally:
            release.set()
        values = await asyncio.gather(*rows, return_exceptions=True)

    errors = []
    for i, value in enumerate(values):
        if i in cancelled:
            assert isinstance(value, asyncio.CancelledError)
        elif i in deadlines:
            assert isinstance(value, DeadlineExceeded)
        else:
            errors.append(abs(value - reference(data[i])))
    stats = engine.snapshot()
    assert (stats.succeeded, stats.cancelled, stats.expired, stats.outstanding) == (
        15,
        6,
        3,
        0,
    )
    assert max(errors) < 1e-5
    attempted = {i for call in calls for i in call}
    assert attempted & (deadlines | cancelled) == {1, 2, 5}
    return {
        "scenario": "Hold a dispatched batch until three callers pass their deadline.",
        "controlled_hold": True,
        "cancelled": sorted(cancelled),
        "deadlines": sorted(deadlines),
        "onnx_calls": calls,
        "max_abs_error": max(errors),
        "stats": asdict(stats),
        "outstanding": stats.outstanding,
    }


if __name__ == "__main__":
    print(json.dumps(asyncio.run(run()), indent=2))
