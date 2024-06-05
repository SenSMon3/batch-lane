import asyncio
import random

import pytest

pytest.importorskip("numpy")
pytest.importorskip("onnx")
pytest.importorskip("onnxruntime")

from batch_lane import Batcher, Limits, Planner  # noqa: E402
from lab.rows import backend, feeds, reference  # noqa: E402


def test_batching_mixed_widths_matches_unpadded_reference_per_row():
    rng = random.Random(39)
    rows = [[rng.uniform(-3, 3) for _ in range(rng.randint(1, 25))] for _ in range(100)]
    model = backend()

    async def scenario():
        limits = Limits(max_padded_tokens=64, max_batch_size=5, max_wait_s=0)
        async with Batcher(model, limits) as engine:
            scores = await engine.map(rows, shape=lambda row: len(row) // 8, tokens=len)
        assert engine.snapshot().batches < len(rows)
        return scores

    assert asyncio.run(scenario()) == pytest.approx([reference(row) for row in rows], rel=1e-5)


def test_packing_rejects_inaccurate_width_metadata():
    planner = Planner()
    planner.put([1, 2, 3], shape="x", tokens=2)
    with pytest.raises(ValueError, match="feature length"):
        feeds(planner.take(force=True))
