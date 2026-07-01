"""Exercise the core with third-party site packages disabled."""

import subprocess
import sys


def test_stdlib_only_runtime_and_ordered_output():
    script = """
import asyncio
import sys
from batch_lane import Batcher, Limits

async def run(batch):
    return [len(value) for value in batch.values]

async def main():
    async with Batcher(run, Limits(max_wait_s=0)) as engine:
        result = await engine.map(["a", "bbb", "cc"], shape=lambda _: "x", tokens=len)
    assert result == [1, 3, 2]
    assert all(name not in sys.modules for name in ["numpy", "onnx", "onnxruntime"])

asyncio.run(main())
"""
    subprocess.run([sys.executable, "-E", "-S", "-B", "-c", script], check=True, timeout=10)
