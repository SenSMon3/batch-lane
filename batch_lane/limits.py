import math
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Limits:
    max_batch_size: int = 8
    max_padded_tokens: int = 4096
    max_pending: int = 256
    max_wait_s: float = 0.005
    deadline_margin_s: float = 0.001
    max_concurrent_batches: int = 1

    def __post_init__(self) -> None:
        for field in (
            "max_batch_size", "max_padded_tokens", "max_pending", "max_concurrent_batches"
        ):
            value = getattr(self, field)
            if type(value) is not int or value < 1:  # noqa: E721 - Reject bool and int subclasses.
                raise ValueError(f"{field} must be a positive integer")
        for field in ("max_wait_s", "deadline_margin_s"):
            value = getattr(self, field)
            if type(value) not in (int, float) or value < 0 or not math.isfinite(value):
                raise ValueError(f"{field} must be finite and nonnegative")
