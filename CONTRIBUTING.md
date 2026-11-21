# Test a scheduler change

Use Python 3.11+ in a virtual environment. The lab creates a small ONNX graph
in memory and runs it on CPU.

~~~sh
python -m pip install ".[lab,dev]"
python -m pytest -q tests/test_concurrency.py tests/test_cancel.py
python -m pytest -q
python -m lab.example
~~~

For scheduling bugs, include arrival order, shape, token count and deadline.
Use the [manual clock](tests/manual.py) or an event to hold a batch at the
boundary you need. Track both delivered results and rows sent to the backend.
A cancelled caller can still consume a row after dispatch.

For a performance change, run `python -m lab.benchmark` on both revisions on
the same machine. Include CPU, thread settings, offered load and tail latency
alongside throughput. See the [experiment notes](docs/experiment.md) for the
workload and cancellation cases.
