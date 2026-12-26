# Batch Lane

[简体中文](README.zh-CN.md)

Batch Lane groups compatible asyncio requests into one inference call. Each caller gets its own result and can cancel or time out independently.

<p align="center">
  <a href="https://sensmon3.github.io/batch-lane/"><img src="docs/batching.svg" width="600" alt="Sixteen inputs share a single ONNX Runtime call."></a>
</p>

[Explore the recorded CPU timelines](https://sensmon3.github.io/batch-lane/) · [Scheduling rules](docs/policy.md) · [Benchmark method](docs/experiment.md)

Move the orange marker to follow one request. Switch between **Burst** and **Waves** to see when waiting for a batch helps.

## Run without a model

The core uses the Python 3.11+ standard library. From the repository root, run

```sh
python -m lab.stdlib
```

To use the package elsewhere, install it with `python -m pip install .`. Supply an async backend that returns one result per row in batch order.

```python
import asyncio
from batch_lane import Batcher, Limits

async def score(batch):
    return [sum(row) for row in batch.values]

async def main():
    limits = Limits(max_batch_size=8, max_padded_tokens=256, max_wait_s=0.003)
    async with Batcher(score, limits) as engine:
        rows = [[1, 2], [3], [4, 5, 6]]
        results = await engine.map(rows, shape=lambda _: "sum", tokens=len)
    print(results)  # [3, 3, 15]

asyncio.run(main())
```

Use `engine.submit(value, shape=key, tokens=length, deadline=when)` for independent requests. Shape keys must identify compatible inputs. The scheduler rotates among ready shapes and caps both batch size and padded token cost. Deadlines use absolute event-loop time. A full queue raises `QueueFull` immediately. A cancelled or expired caller never interrupts another row in the same batch.

## Try ONNX Runtime on CPU

```sh
python -m pip install ".[lab,dev]"
python -m lab.example
python -m lab.benchmark
python -m pytest -q
```

The lab generates a small masked RMS graph in memory and checks every result against a scalar calculation. It measures packing, Python scheduling and CPU call overhead on one machine. Timing depends on arrival patterns, hardware and OS timer resolution.

In the [recorded run](docs/experiment.md), a burst of 192 rows took 12 model calls with immediate packing. For smaller waves, adding an 8 ms window reduced the call count from 10 to 5 while p95 latency rose from 1.09 to 16.22 ms.

For an existing ONNX graph, install `python -m pip install ".[cpu]"` and use [OnnxCPU](batch_lane/onnx_cpu.py) with your own input packer and output decoder. The [example adapter](lab/rows.py) shows how to build a length mask.
