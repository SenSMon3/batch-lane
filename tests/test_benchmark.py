import asyncio

import pytest

pytest.importorskip("numpy")
pytest.importorskip("onnx")
pytest.importorskip("onnxruntime")

from lab.benchmark import benchmark, recording  # noqa: E402
from lab.measure import Observation, Span, Trial  # noqa: E402
from lab.workload import LOADS, POLICIES  # noqa: E402


def test_median_selection_keeps_one_complete_trial_instead_of_mixing_metrics():
    trials = [
        Trial([Observation(1, end, 0, 2)], [Span(1.1, 1.2, 1, 2, "size")])
        for end in [20, 2, 6, 8, 3]
    ]
    report = recording(LOADS[0], POLICIES[0], trials)
    assert report["selected"] == 2
    assert report["rows"][0]["received"] == 6
    assert len(report["runs"]) == 5


@pytest.mark.parametrize("n", [0, -1, 4])
def test_repeats_must_have_a_unique_middle_index(n):
    with pytest.raises(ValueError):
        asyncio.run(benchmark(n))
