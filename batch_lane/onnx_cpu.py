"""Optional CPU adapter. Importing batch_lane itself never imports NumPy or ONNX."""

import asyncio
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Generic, TypeVar

import numpy as np
import onnxruntime as ort

from .planner import Batch

T = TypeVar("T")
R = TypeVar("R")


class OnnxCPU(Generic[T, R]):
    """Run a reusable CPU session with application-supplied input and output adapters."""

    def __init__(
        self,
        model: str | Path | bytes,
        *,
        feeds: Callable[[Batch[T]], Mapping[str, np.ndarray]],
        output: str,
        decode: Callable[[np.ndarray], Sequence[R]],
        threads: int = 1,
    ):
        if type(threads) is not int or threads < 1:  # noqa: E721 - Reject bool and int subclasses.
            raise ValueError("threads must be a positive integer")
        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        options.inter_op_num_threads = 1
        options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        self.session = ort.InferenceSession(
            model, sess_options=options, providers=["CPUExecutionProvider"]
        )
        if output not in {item.name for item in self.session.get_outputs()}:
            raise ValueError(f"Unknown graph output: {output}")
        self.feeds = feeds
        self.output = output
        self.decode = decode

    def predict(self, batch: Batch[T]) -> Sequence[R]:
        [scores] = self.session.run([self.output], dict(self.feeds(batch)))
        if not isinstance(scores, np.ndarray) or scores.ndim == 0:
            raise ValueError("Expected a tensor with a batch dimension")
        if scores.shape[0] != len(batch.rows):
            raise ValueError("Output batch dimension changed")
        return self.decode(scores)

    async def __call__(self, batch: Batch[T]) -> Sequence[R]:
        # Include packing and decoding in the offloaded work, not just the native call.
        return await asyncio.to_thread(self.predict, batch)
