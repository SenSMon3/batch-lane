import pytest

pytest.importorskip("numpy")
pytest.importorskip("onnx")
pytest.importorskip("onnxruntime")

from lab.workload import LOADS, POLICIES, features, percentile  # noqa: E402


def test_experiment_reuses_inputs_and_varies_only_the_scheduling_policy():
    assert features(10) == features(100)[:10]
    burst, waves = LOADS
    assert set(burst.offsets()) == {0}
    assert waves.offsets()[:7] == [0, 0, 0, 3, 3, 3, 6]
    assert {p.limits(60).max_concurrent_batches for p in POLICIES} == {1}
    assert {p.limits(60).max_padded_tokens for p in POLICIES} == {1024}


def test_nearest_rank_percentiles_include_tail_outliers():
    points = [5000, *range(1, 20)]
    assert percentile(points, 0.5) == 10
    assert percentile(points, 0.95) == 19
    assert percentile(points, 1) == 5000
