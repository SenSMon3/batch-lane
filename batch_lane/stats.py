"""Cumulative counters. A snapshot never retains a row, result or shape key."""

from dataclasses import dataclass


@dataclass(slots=True)
class Stats:
    accepted: int = 0
    overloaded: int = 0
    pending: int = 0
    active_batches: int = 0
    scheduled_batches: int = 0
    batches: int = 0
    failed_batches: int = 0
    succeeded: int = 0
    failed: int = 0
    cancelled: int = 0
    expired: int = 0
    padded_tokens: int = 0
    useful_tokens: int = 0

    @property
    def padding_fraction(self) -> float:
        return 1 - self.useful_tokens / self.padded_tokens if self.padded_tokens else 0.0

    @property
    def outstanding(self) -> int:
        return self.accepted - self.succeeded - self.failed - self.cancelled - self.expired
