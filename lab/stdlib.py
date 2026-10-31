"""Run a stand-in backend without any optional packages."""

import asyncio

from batch_lane import Batch, Batcher, Limits


async def infer(batch: Batch[str]) -> list[int]:
    print(f"{batch.shape} | {batch.reason} | {len(batch.rows)} rows | {batch.padded_tokens} slots")
    await asyncio.sleep(0)
    return [len(text) for text in batch.values]


async def main() -> None:
    limits = Limits(max_batch_size=2, max_wait_s=0.005, max_padded_tokens=16)
    async with Batcher(infer, limits) as engine:
        jobs = [("en", "one"), ("es", "cuatro"), ("en", "three")]
        deadline = asyncio.get_running_loop().time() + 1
        futures = [
            engine.submit(text, shape=language, tokens=len(text), deadline=deadline)
            for language, text in jobs
        ]
        print("Lengths in request order", await asyncio.gather(*futures))
    print("Backend calls", engine.snapshot().batches)


if __name__ == "__main__":
    asyncio.run(main())
