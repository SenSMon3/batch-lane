import json
from collections import Counter
from pathlib import Path

import pytest

pytest.importorskip("numpy")
pytest.importorskip("onnx")
pytest.importorskip("onnxruntime")

from lab.measure import Observation, Span, Trial  # noqa: E402


def test_published_statistics_recompute_from_the_selected_cpu_observations():
    source = Path("docs/results.js").read_text(encoding="utf-8").strip()
    prefix = "window.BATCH_LANE = "
    assert source.startswith(prefix) and source.endswith(";")
    report = json.loads(source[len(prefix) : -1])
    assert report["environment"]["provider"] == "CPUExecutionProvider"
    assert len(report["recordings"]) == 6
    for trace in report["recordings"]:
        rows = [Observation(**row) for row in trace["rows"]]
        calls = [Span(**span) for span in trace["spans"]]
        assert len(rows) == trace["load"]["count"]
        assert Counter(row.call for row in rows) == {i: c.size for i, c in enumerate(calls)}
        for row in rows:
            call = calls[row.call]
            assert row.submitted <= call.start <= call.end <= row.received
            assert row.tokens <= call.width
            assert call.size * call.width <= 1024
        selected = trace["runs"][trace["selected"]]
        assert selected == Trial(rows, calls).summary()
        elapsed = sorted(run["elapsedMs"] for run in trace["runs"])
        assert selected["elapsedMs"] == elapsed[len(elapsed) // 2]
