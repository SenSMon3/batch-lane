# Batch Lane

Dynamic batching for Python `asyncio`. Give `Batcher` an async function that takes a batch and returns one result per row, in order.

[简体中文](README.zh-CN.md) · [Interactive timeline](https://sensmon3.github.io/batch-lane/) · [Scheduling rules](docs/policy.md)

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

Run this from the checkout with Python 3.11+ or install the package with `python -m pip install .`. The core uses only the standard library.

For independent callers, use `engine.submit(value, shape=key, tokens=length, deadline=when)`. It returns a future. Submit the requests before awaiting them so they can share a batch.

- Give inputs the same `shape` key only if the backend can process them together. Include the model and dtype when those can differ.
- The scheduler rotates through ready shapes. It limits both the number of rows and the token count after padding.
- `deadline` is an absolute time on the event loop's clock. A full queue raises `QueueFull` immediately.

## Inspect a batch

```sh
python -m lab.stdlib
```

This example submits English, Spanish and English text in that order. The two English strings share a call. The Spanish string runs separately. The caller still gets `[3, 6, 5]` in submission order.

Each caller can cancel independently. Cancelling a queued row can save work. Once the backend has taken a batch, the other rows keep running. In the [cancellation test](docs/experiment.md#which-rows-still-get-computed), six callers cancelled and three timed out. Three of those nine rows still ran on the CPU.

## ONNX Runtime

For an existing graph, run `python -m pip install ".[cpu]"`. Supply [OnnxCPU](batch_lane/onnx_cpu.py) with an input packer and an output decoder. [lab/rows.py](lab/rows.py) builds a length mask for variable-length input.

To run the benchmark, install the lab dependencies. The lab builds a small masked RMS graph in memory and checks each result against a scalar calculation.

```sh
python -m pip install ".[lab,dev]"
python -m lab.example
python -m lab.benchmark
python -m lab.interruptions
python -m pytest -q
```

### CPU timings

[One Windows run](docs/experiment.md), with the same ONNX Runtime session and a limit of 16 rows per batch. Times include Python scheduling, packing and inference.

| Arrival pattern | Max wait | Calls | p95 latency |
| --- | ---: | ---: | ---: |
| 60 rows in waves | 0 ms | 9 | 0.98 ms |
| 60 rows in waves | 8 ms | 5 | 16.94 ms |
| 192 rows at once | 0 ms | 12 | 3.31 ms |
| 192 rows at once | 8 ms | 12 | 3.45 ms |

With all 192 rows already queued, every batch was full. Waiting only reduced the call count for staggered arrivals. The 8 ms setting limits how long the scheduler waits for more rows. The OS can wake it later, and the backend still has to run.

## License

[PolyForm Noncommercial 1.0.0](LICENSE.md) applies to the original code. Commercial use outside its terms requires separate permission. See [NOTICE](NOTICE) for scope and attribution.
