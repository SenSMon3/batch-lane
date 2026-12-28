# Batch Lane

Batch Lane groups concurrent `asyncio` requests into a single backend call when their inputs are compatible. Each caller gets its own future.

[简体中文](README.zh-CN.md) · [Batch timeline](https://sensmon3.github.io/batch-lane/?view=race) · [Scheduling rules](docs/policy.md)

## Batch requests by key

From a checkout, run `python -m lab.stdlib` with Python 3.11 or later. To use `Batcher` in another project, install it with `python -m pip install .`. The core has no runtime dependencies.

```python
import asyncio
from batch_lane import Batcher, Limits

async def lengths(batch):
    return [len(text) for text in batch.values]

async def main():
    jobs = [("en", "one"), ("es", "cuatro"), ("en", "three")]
    limits = Limits(max_batch_size=2, max_padded_tokens=16, max_wait_s=0.005)
    async with Batcher(lengths, limits) as engine:
        pending = [
            engine.submit(text, shape=lang, tokens=len(text))
            for lang, text in jobs
        ]
        print(await asyncio.gather(*pending))  # [3, 6, 5]
    print(engine.snapshot().batches)  # 2

asyncio.run(main())
```

Here the key is the language. Both English strings go to `lengths` together. The Spanish string gets a separate call. `gather` returns all three lengths in the order you submitted them.

Use a key like `(model, dtype)` if you serve several models. The example counts characters. For a tokenizer, pass the length of the encoded sequence. The two English rows use 10 slots after padding, twice the length of `"three"`.

## Limits

- Submit independent requests before awaiting them. For a collection of inputs, `engine.map` handles that for you.
- `max_wait_s` controls how long a queue waits for more rows. To limit an individual request, pass an absolute `deadline` from `asyncio.get_running_loop().time()`. A full queue raises `QueueFull` immediately.
- Cancelling a queued request frees its slot. After dispatch, the backend finishes the batch. See the [cancellation measurements](docs/experiment.md#which-rows-still-get-computed).

## ONNX Runtime

For CPU inference, install `python -m pip install ".[cpu]"`. [OnnxCPU](batch_lane/onnx_cpu.py) loads an ONNX file or model bytes. Pass the output name and two functions, `feeds` to pack the rows and `decode` to split the results. [lab/rows.py](lab/rows.py) shows how to mask padded values.

With a 16-row limit, waiting 8 ms cut 60 staggered requests from nine calls to five. The tradeoff was higher p95 latency. When all 192 requests arrived together, both settings filled every batch.

| Input | Max wait | Calls | p95 latency |
| --- | ---: | ---: | ---: |
| 60 rows in waves | 0 ms | 9 | 0.98 ms |
| 60 rows in waves | 8 ms | 5 | 16.94 ms |
| 192 rows at once | 0 ms | 12 | 3.31 ms |
| 192 rows at once | 8 ms | 12 | 3.45 ms |

These [Windows measurements](docs/experiment.md) include scheduling, packing and inference on a small RMS graph. To run the benchmark and check the outputs against a scalar implementation, use the following commands from the checkout.

```sh
python -m pip install ".[lab,dev]"
python -m lab.example
python -m lab.benchmark
python -m lab.interruptions
python -m pytest -q
```

## License

[PolyForm Noncommercial 1.0.0](LICENSE.md) applies to the original code. Commercial use outside its terms requires separate permission. See [NOTICE](NOTICE) for scope and attribution.
