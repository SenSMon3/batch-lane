import asyncio

import pytest

pytest.importorskip("numpy")
pytest.importorskip("onnx")
pytest.importorskip("onnxruntime")

from lab.measure import Observation, Span, Trial, measure  # noqa: E402
from lab.rows import backend  # noqa: E402
from lab.workload import POLICIES, Load  # noqa: E402


def test_summary_uses_first_admission_to_last_delivery_and_counts_padding():
    trial = Trial(
        [Observation(10, 14, 0, 1), Observation(11, 15, 0, 3)],
        [Span(12, 13, 2, 3, "size")],
    )
    assert trial.summary() == {
        "elapsedMs": 5,
        "rowsPerSecond": 400,
        "p50Ms": 4,
        "p95Ms": 4,
        "calls": 1,
        "paddingPct": 33.33,
    }


@pytest.mark.parametrize("policy", POLICIES)
def test_observed_backend_spans_include_every_real_cpu_result(policy):
    trial = asyncio.run(measure(backend(), Load("tiny", 32, 32, 0), policy))
    assert len(trial.rows) == 32
    assert sum(call.size for call in trial.calls) == 32
    assert all(c.size <= policy.size and c.width * c.size <= 1024 for c in trial.calls)
    assert trial.summary()["p95Ms"] > 0
    assert len(trial.calls) == (32 if policy.size == 1 else 2)
