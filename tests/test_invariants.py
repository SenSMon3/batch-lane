"""Seeded workloads exercise policy interactions at queue boundaries."""

import random
from collections import defaultdict

import pytest
from test_planner import Clock

from batch_lane import Limits, Planner


@pytest.mark.parametrize("seed", [0, 1, 2, 3, 17, 341])
def test_mixed_workload_never_loses_duplicates_reorders_or_overpacks(seed):
    rng = random.Random(seed)
    now = Clock()
    planner = Planner(
        Limits(max_wait_s=2, max_batch_size=5, max_padded_tokens=48, max_pending=400),
        clock=now,
    )
    expected, actual = defaultdict(list), defaultdict(list)
    pending = {}

    def verify(batch):
        assert 1 <= len(batch.rows) <= 5
        assert batch.useful_tokens <= batch.padded_tokens <= 48
        assert all(row.shape == batch.shape for row in batch.rows)
        for row in batch.rows:
            assert pending.pop(row.id) is row
            actual[row.shape].append(row.value)

    for index in range(300):
        now.now += rng.random() / 4
        shape = rng.choice("aaabbc")
        row = planner.put(index, shape=shape, tokens=rng.randint(1, 18))
        pending[row.id] = row
        expected[shape].append(index)
        if rng.random() < 0.2:
            victim = rng.choice(list(pending))
            dropped = planner.discard(victim)
            assert pending.pop(victim) is dropped
            expected[dropped.shape].remove(dropped.value)
        if batch := planner.take():
            verify(batch)
        assert len(planner) == len(pending)
    while batch := planner.take(force=True):
        verify(batch)
    assert actual == expected
    assert not pending
