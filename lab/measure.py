"""Measure user-visible latency and backend spans with one monotonic clock."""

import asyncio
import math
import time
from dataclasses import dataclass

from batch_lane import Batch, Batcher
from batch_lane.onnx_cpu import OnnxCPU

from .rows import Features, reference
from .workload import Load, Policy, features, percentile


@dataclass(frozen=True)
class Span:
    start: float
    end: float
    size: int
    width: int
    reason: str


@dataclass(frozen=True)
class Observation:
    submitted: float
    received: float
    call: int
    tokens: int


@dataclass(frozen=True)
class Trial:
    rows: list[Observation]
    calls: list[Span]

    def summary(self) -> dict:
        elapsed = max(r.received for r in self.rows) - min(r.submitted for r in self.rows)
        latency = [r.received - r.submitted for r in self.rows]
        padded = sum(c.size * c.width for c in self.calls)
        return {
            "elapsedMs": round(elapsed, 4),
            "rowsPerSecond": round(1000 * len(self.rows) / elapsed, 1),
            "p50Ms": round(percentile(latency, 0.5), 4),
            "p95Ms": round(percentile(latency, 0.95), 4),
            "calls": len(self.calls),
            "paddingPct": round(100 * (1 - sum(r.tokens for r in self.rows) / padded), 2),
        }


async def measure(cpu: OnnxCPU[Features, float], load: Load, policy: Policy) -> Trial:
    inputs = features(load.count)
    offsets = load.offsets()
    submitted = [0.0] * load.count
    received = [0.0] * load.count
    call_for = [-1] * load.count
    calls: list[Span] = []

    def ms() -> float:
        return (time.perf_counter_ns() - start) / 1_000_000

    async def invoke(batch: Batch[Features]):
        began = ms()
        output = await cpu(batch)
        ended = ms()
        for row in batch.rows:
            call_for[row.id - 1] = len(calls)
        calls.append(Span(began, ended, len(batch.rows), batch.width, batch.reason))
        return output

    async with Batcher(invoke, policy.limits(load.count)) as engine:
        futures = []
        start = time.perf_counter_ns()
        for i, values in enumerate(inputs):
            if i and offsets[i] != offsets[i - 1]:
                # Sleep to absolute targets and save actual admission timestamps as observed.
                await asyncio.sleep(max(0, offsets[i] - ms()) / 1000)
            submitted[i] = ms()
            future = engine.submit(values, shape="rms", tokens=len(values))
            future.add_done_callback(lambda _, idx=i: received.__setitem__(idx, ms()))
            futures.append(future)
        results = await asyncio.gather(*futures)

    if engine.snapshot().succeeded != load.count:
        raise RuntimeError("An input did not complete")
    rows = []
    for i, (result, values) in enumerate(zip(results, inputs, strict=True)):
        if not math.isclose(result, reference(values), abs_tol=1e-6, rel_tol=1e-5):
            raise RuntimeError(f"Incorrect inference result at index {i}")
        call = call_for[i]
        if call < 0 or not submitted[i] <= calls[call].start <= calls[call].end <= received[i]:
            raise RuntimeError(f"Inconsistent timestamps at index {i}")
        rows.append(Observation(submitted[i], received[i], call, len(values)))
    return Trial(rows, calls)
