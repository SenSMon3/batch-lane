# CPU experiment

The lab builds a six-node ONNX graph in memory. Each row holds 8 to 64 floating-point values. The graph squares them, applies a padding mask, divides the sum by the valid length and takes a square root. A separate Python calculation checks every output using a relative tolerance of 1e-5 and absolute tolerance of 1e-6.

## Reproduce

Run from the repository root in a virtual environment.

```sh
python -m pip install ".[lab]"
python -m lab.benchmark --repeats 5 --json measurements.json
```

Use `--write docs/results.js` to refresh the [offline explorer](index.html). The file includes all summary rows and the selected trial's per-request timestamps. No model weights or external services are required.

## Recorded observations

The [published capture](results.js) was recorded at the source tree listed below on Windows AMD64 with Python 3.13.9, NumPy 2.3.5, ONNX Runtime 1.32.0 and `CPUExecutionProvider` with one intra-op thread. Seed 417 fixes the feature rows. The same session handled each workload after a 64-row warmup. Three policies rotated in order across five trials. Each table row uses the complete trial with median elapsed time. This workload has no cancellations or request deadlines.

| Workload | Policy | Calls | Rows/s | p50 ms | p95 ms | Padding |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Burst | One by one | 192 | 6,703.5 | 14.6260 | 26.6845 | 0% |
| Burst | Pack now | 12 | 56,648.9 | 1.9502 | 2.9652 | 41.74% |
| Burst | Wait 8 ms | 12 | 51,463.5 | 2.2698 | 3.3333 | 41.74% |
| Waves | One by one | 60 | 951.6 | 1.5765 | 2.6789 | 0% |
| Waves | Pack now | 10 | 967.7 | 0.7825 | 1.0855 | 38.80% |
| Waves | Wait 8 ms | 5 | 788.8 | 15.8508 | 16.2180 | 41.34% |

Burst submits all 192 requests in one loop turn. Waves target three rows every 3 ms for 60 rows. Timer resolution and other activity affect actual arrival times. Multiple waves can arrive together, and an 8 ms wait setting can lead to longer observed delays. The explorer plots observed times.

The baseline uses the same scheduler and thread offload with a one-row limit. Both packing policies allow 16 rows and 1,024 padded slots per call. When the backlog already fills every batch, both policies can run immediately. Differences in that case reflect run variation. For sparse arrivals, the window trades response latency for fewer calls.

## Reading the timeline

- Queue time runs from submission to entry into the backend coroutine.
- CPU call time includes thread-pool scheduling, input packing, ONNX Runtime and output decoding.
- Delivery time runs from backend return to the future's completion callback.
- Throughput divides all completed rows by the interval from first submission to last callback. It includes arrival gaps. Tail latency uses nearest rank. Padding measures unused input positions after packing.

These numbers describe a tiny CPU graph and local scheduling overhead. They do not predict model-server capacity, accelerator speed or large-model throughput.

The implementation uses [ONNX graph helpers](https://onnx.ai/onnx/api/helper.html), [ONNX Runtime InferenceSession](https://onnxruntime.ai/docs/api/python/api_summary.html#inferencesession) and [asyncio.to_thread](https://docs.python.org/3.11/library/asyncio-task.html#running-in-threads).

### Reproduce the original source tree

The recording predates two cancellation fixes. The input contains no cancellations or deadlines. To inspect the exact benchmark code, match the tree ID in the right column of the Git log and use the commit on the left in a separate checkout.

```sh
git log --format='%H %T' --all | grep 04aba8cac56ca58e332ba294c0c9b767ddf1746c
```
