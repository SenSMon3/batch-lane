# Scheduling rules

## Admission

Use one `Batcher` per event loop and enter it once as an async context manager. `submit` returns an asyncio future synchronously. Await it for a result, or cancel it to withdraw a request. Submit all independent jobs before awaiting to allow them to share a batch.

```python
async with Batcher(backend, Limits(max_pending=64)) as engine:
    when = asyncio.get_running_loop().time() + 0.050
    a = engine.submit(first, shape=("encoder", "f32"), tokens=len(first), deadline=when)
    b = engine.submit(second, shape=("encoder", "f32"), tokens=len(second))
    results = await asyncio.gather(a, b, return_exceptions=True)
```

Provide truthful token lengths and an immutable, hashable shape key. The key should include every dimension that must agree, such as model, dtype and non-padded feature dimensions. The scheduler treats payloads as opaque references. Keep them unchanged while the backend is using them.

| Limit | Default | Scope |
| --- | ---: | --- |
| `max_batch_size` | 8 | Rows in one backend call |
| `max_padded_tokens` | 4096 | Row count times longest row |
| `max_wait_s` | 0.005 | Delay from the oldest queued arrival to eligibility |
| `deadline_margin_s` | 0.001 | How early a deadline makes the queue ready |
| `max_pending` | 256 | Total waiting rows across all shapes |
| `max_concurrent_batches` | 1 | Simultaneous backend calls |

A size of zero or a single row over the token budget raises `ValueError`. When the queue is full, `QueueFull` signals immediate backpressure. Executing rows are separate, so the upper bound on admitted work is pending capacity plus concurrent batches times maximum batch size.

## Dispatch

Queues are FIFO within a shape. A batch takes the largest compatible prefix. For lengths 2, 3 and 6 with 12 available token slots, the first two need 6 slots together. Adding the third would require 18 slots. The scheduler sends the pair and leaves the third row queued.

A batch is ready when a size or padding limit binds, the oldest row's wait window closes, a deadline enters its margin, or the context is draining. A zero wait still merges requests pending in the same event-loop turn. After one dispatch, the shape moves to the end of the ready rotation. A deadline advances eligibility, but it cannot preempt a running job or guarantee a response time.

Deadlines are absolute `loop.time()` values. Expired rows raise `DeadlineExceeded`, including those whose model call finishes too late. A cancelled queued row gives up its slot immediately. A running batch keeps its execution slot until the backend returns, even if every caller cancels. This avoids overbooking native workers. Exiting the context drains all accepted work. A backend that never returns can hold shutdown open. Configure timeouts at the backend when needed.

## Results and failures

Return a sequence in the exact order of `batch.rows`. A `Rejected("reason")` value fails only that row. A raised exception or wrong result count fails every remaining row in that batch with `BatchFailed`. Later batches are independent. `map` uses bounded windows, preserves input order and cancels unfinished siblings if a window fails. For independent per-row errors, use `submit` and `gather(..., return_exceptions=True)`.

`snapshot()` returns counts and a padding fraction without retaining input data. Counts apply to one instance. `scheduled_batches` counts worker tasks created. `batches` counts actual backend calls. Before a worker starts, the scheduler removes cancelled and expired rows and recomputes padding. An empty batch makes no model call. Once inference starts, an in-flight cancellation still counts its share of the dispatched padded batch.

For deterministic policy tests, instantiate `Planner(limits, clock=callable)` and drive `put`, `take`, `discard` and `next_wake` directly. Async tests can inject a clock implementing `time()` and `call_at()`. See [the manual clock](../tests/manual.py) and [deadline tests](../tests/test_clock.py).
