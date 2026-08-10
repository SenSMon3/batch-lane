import asyncio
import json
import subprocess
import sys

import pytest

pytest.importorskip("numpy")
pytest.importorskip("onnx")
pytest.importorskip("onnxruntime")

from lab.interruptions import run  # noqa: E402


def test_interrupted_rows_keep_their_slots_only_after_dispatch():
    actual = asyncio.run(run())
    output = subprocess.check_output([sys.executable, "-m", "lab.interruptions"], text=True)
    recorded = json.loads(output)
    for trace in (actual, recorded):
        assert trace["outstanding"] == 0
        assert trace["max_abs_error"] < 1e-5
        results = trace["stats"]
        assert (results["succeeded"], results["cancelled"], results["expired"]) == (15, 6, 3)
        sent = [idx for call in trace["onnx_calls"] for idx in call]
        assert len(sent) == len(set(sent)) == 18
        assert set(sent).intersection(trace["cancelled"]) == {1, 5}
        assert set(sent).intersection(trace["deadlines"]) == {2}
    assert actual["onnx_calls"] == recorded["onnx_calls"]
