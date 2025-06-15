import asyncio
import threading

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("onnx")
pytest.importorskip("onnxruntime")

from batch_lane import Batcher, Limits  # noqa: E402
from batch_lane.onnx_cpu import OnnxCPU  # noqa: E402
from lab.model import model_bytes  # noqa: E402


def test_adapter_reuses_a_cpu_session_off_the_event_loop():
    loop_thread = threading.get_ident()
    threads = []

    def feeds(batch):
        threads.append(threading.get_ident())
        values = np.array(batch.values, dtype=np.float32)
        return {"values": values, "mask": np.ones_like(values)}

    cpu = OnnxCPU(model_bytes(), feeds=feeds, output="score", decode=lambda x: x.tolist())

    async def scenario():
        async with Batcher(cpu, Limits(max_batch_size=2, max_wait_s=0)) as engine:
            return await engine.map([[-2], [0], [4]], shape=len, tokens=len)

    assert asyncio.run(scenario()) == [2.0, 0.0, 4.0]
    assert len(threads) == 2
    assert loop_thread not in threads


def test_invalid_output_is_rejected_before_first_batch():
    with pytest.raises(ValueError, match="Unknown graph output"):
        OnnxCPU(model_bytes(), feeds=lambda _: {}, output="missing", decode=list)
