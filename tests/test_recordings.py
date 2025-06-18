import json
from collections import Counter

import pytest

pytest.importorskip("numpy")
pytest.importorskip("onnx")
pytest.importorskip("onnxruntime")

from lab.benchmark import main  # noqa: E402
from lab.measure import Observation, Span, Trial  # noqa: E402


def test_cpu_recording_round_trip(tmp_path, monkeypatch):
    output = tmp_path / "docs" / "results.js"
    raw = tmp_path / "measurements.json"
    monkeypatch.setattr("sys.argv", ["lab.benchmark", "--write", str(output), "--json", str(raw)])
    main()
    source = output.read_text(encoding="utf-8").strip()
    prefix = "window.BATCH_LANE = "
    assert source.startswith(prefix) and source.endswith(";")
    report = json.loads(source[len(prefix) : -1])
    assert report == json.loads(raw.read_text(encoding="utf-8"))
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
