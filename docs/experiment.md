# CPU experiment

[简体中文](experiment.zh-CN.md) · [Interactive timeline](https://sensmon3.github.io/batch-lane/)

With 60 rows arriving in waves, an 8 ms batching window cut the number of calls from nine to five. The p95 latency went from 0.98 ms to 16.94 ms. When 192 rows arrived together, both policies needed 12 calls.

The lab builds a six-node ONNX graph in memory. Each row holds 8 to 64 floating-point values. The graph squares them, applies a padding mask, divides the sum by the valid length and takes a square root. A separate Python calculation checks every output using a relative tolerance of 1e-5 and absolute tolerance of 1e-6.

## Reproduce

Run from the repository root in a virtual environment.

```sh
python -m pip install ".[lab]"
python -m lab.benchmark --repeats 5 --json measurements.json
```

Use `--write docs/results.js` to refresh the [offline explorer](index.html). The file includes all summary rows and the selected trial's per-request timestamps. No model weights or external services are required.

## Recorded observations

The [published capture](results.js) was recorded from [commit `5570782`](https://github.com/SenSMon3/batch-lane/tree/55707829a1534a5b5915f4ede243854fd5d83b7e) on Windows AMD64 with Python 3.13.9, NumPy 2.3.5, ONNX Runtime 1.32.0 and `CPUExecutionProvider` with one intra-op thread. Seed 417 fixes the feature rows. The same session handled each workload after a 64-row warmup. Three policies rotated in order across five trials. Each table row uses the complete trial with median elapsed time. This workload has no cancellations or request deadlines.

| Workload | Policy | Calls | Rows/s | p50 ms | p95 ms | Padding |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Burst | One by one | 192 | 7,178.1 | 13.7560 | 24.9480 | 0.00% |
| Burst | Pack now | 12 | 52,014.2 | 1.9036 | 3.3065 | 41.74% |
| Burst | Wait 8 ms | 12 | 50,450.6 | 2.1324 | 3.4477 | 41.74% |
| Waves | One by one | 60 | 943.7 | 1.6037 | 2.6378 | 0.00% |
| Waves | Pack now | 9 | 988.5 | 0.7789 | 0.9811 | 39.35% |
| Waves | Wait 8 ms | 5 | 780.6 | 15.6888 | 16.9443 | 41.23% |

Burst submits all 192 requests in one loop turn. Waves target three rows every 3 ms for 60 rows. Timer resolution and other activity affect actual arrival times. Multiple waves can arrive together, and an 8 ms wait setting can lead to longer observed delays. The explorer plots observed times.

The baseline uses the same scheduler and thread offload with a one-row limit. Both packing policies allow 16 rows and 1,024 padded slots per call. When the backlog already fills every batch, both policies can run immediately. Differences in that case reflect run variation. For sparse arrivals, the window trades response latency for fewer calls.

## Reading the timeline

- Queue time runs from submission to entry into the backend coroutine.
- CPU call time includes thread-pool scheduling, input packing, ONNX Runtime and output decoding.
- Delivery time runs from backend return to the future's completion callback.
- Throughput divides all completed rows by the interval from first submission to last callback. It includes arrival gaps. Tail latency uses nearest rank. Padding measures unused input positions after packing.

These numbers describe a tiny CPU graph and local scheduling overhead. They do not predict model-server capacity, accelerator speed or large-model throughput.

The implementation uses [ONNX graph helpers](https://onnx.ai/onnx/api/helper.html), [ONNX Runtime InferenceSession](https://onnxruntime.ai/docs/api/python/api_summary.html#inferencesession) and [asyncio.to_thread](https://docs.python.org/3.11/library/asyncio-task.html#running-in-threads).

## Which rows still get computed?

Run `python -m lab.interruptions` to see what happens when a caller leaves. This separate check deliberately holds the first batch in the backend until the deadlines pass. Its timings are excluded from the table above.

Of 24 rows, six were cancelled and three expired. All 15 remaining rows matched the scalar reference. The first eight rows had already been dispatched, including two cancelled rows and one expired row. Those three still used CPU time. The six interrupted rows that were still waiting never reached ONNX.

The [recorded row IDs](interruptions.json) are zero-based. Compare `cancelled` and `deadlines` with `onnx_calls` to see which work could still be avoided.
