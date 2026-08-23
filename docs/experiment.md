# CPU experiment

[简体中文](experiment.zh-CN.md) · [Interactive timeline](index.html)

The lab builds a six-node ONNX graph in memory. Each row holds 8 to 64 floating-point values. The graph squares them, applies a padding mask, divides the sum by the valid length and takes a square root. A separate Python calculation checks every output using a relative tolerance of 1e-5 and absolute tolerance of 1e-6.

## Reproduce

Run from the repository root in a virtual environment.

```sh
python -m pip install ".[lab]"
python -m lab.benchmark --repeats 5 --json measurements.json
```

Open `docs/index.html` and select `measurements.json`. No model download or server is required.

## Workloads

Seed 417 fixes the inputs. After a 64-row warmup the lab rotates three policies across five trials. For each policy it shows the complete trial with the median elapsed time.

Keep the JSON with each comparison. Its `environment` field records the Python, NumPy and ONNX Runtime versions, execution provider and CPU thread count.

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

Run `python -m lab.interruptions` separately. It holds the first batch in the backend until the deadlines pass. Compare the zero-based IDs in `cancelled` and `deadlines` with `onnx_calls` to see which rows still reached ONNX.
