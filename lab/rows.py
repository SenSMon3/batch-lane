"""A concrete float sequence adapter for the masked RMS graph."""

import math
from collections.abc import Sequence

import numpy as np

from batch_lane import Batch
from batch_lane.onnx_cpu import OnnxCPU

from .model import model_bytes

Features = Sequence[float]


def feeds(batch: Batch[Features]) -> dict[str, np.ndarray]:
    values = np.zeros((len(batch.rows), batch.width), dtype=np.float32)
    mask = np.zeros_like(values)
    for index, row in enumerate(batch.rows):
        if len(row.value) != row.tokens:
            raise ValueError("Declared token count differs from feature length")
        values[index, : row.tokens] = row.value
        mask[index, : row.tokens] = 1
    return {"values": values, "mask": mask}


def backend() -> OnnxCPU[Features, float]:
    return OnnxCPU(
        model_bytes(), feeds=feeds, output="score", decode=lambda scores: scores.tolist()
    )


def reference(row: Features) -> float:
    return math.sqrt(math.fsum(x * x for x in row) / len(row))
