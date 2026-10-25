# Batch Lane

Batch compatible `asyncio` requests into a single inference call. Each caller gets its own result and can cancel without cancelling the other requests.

## Is it worth waiting 8 ms?

Compare 192 requests arriving together with 60 arriving in waves. Check how many calls waiting saves and how long the slowest requests wait.

[Explore the timeline](docs/index.html) · [Benchmark method](docs/experiment.md) · [Scheduling rules](docs/policy.md) · [简体中文](README.zh-CN.md)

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
python -m lab.benchmark --json measurements.json
python -m lab.interruptions
python -m pytest -q
```

Open `docs/index.html` and choose `measurements.json`.

The lab generates a small masked RMS graph in memory and checks every result against a scalar calculation. It measures packing, Python scheduling and CPU call overhead on one machine. Timing depends on arrival patterns, hardware and OS timer resolution.

See [which rows still run after cancellation](docs/experiment.md#which-rows-still-get-computed).

For an existing ONNX graph, install `python -m pip install ".[cpu]"` and use [OnnxCPU](batch_lane/onnx_cpu.py) with your own input packer and output decoder. The [example adapter](lab/rows.py) shows how to build a length mask.

## License

[PolyForm Noncommercial 1.0.0](LICENSE.md) applies to the original code. Commercial use outside its terms requires separate permission. See [NOTICE](NOTICE) for scope and attribution.
