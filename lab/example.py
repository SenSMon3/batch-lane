"""Run with python -m lab.example after installing the lab extra."""

import asyncio

from batch_lane import Batcher, Limits

from .rows import backend


async def main() -> None:
    inputs = [[3.0, 4.0], [-7.0], [1.0, 0.0, 0.0, 1.0]]
    async with Batcher(backend(), Limits(max_batch_size=3)) as engine:
        scores = await engine.map(inputs, shape=lambda _: "rms", tokens=len)
    print("Scores", [round(score, 4) for score in scores])
    print("Model calls", engine.snapshot().batches)


if __name__ == "__main__":
    asyncio.run(main())
