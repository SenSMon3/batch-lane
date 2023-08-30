import pytest
from test_planner import Clock

from batch_lane import DeadlineExceeded, Limits, Planner


def test_urgent_tail_advances_prefix_without_reordering_it():
    now = Clock()
    planner = Planner(Limits(max_wait_s=20, deadline_margin_s=2), clock=now)
    planner.put("older", shape="x", tokens=2)
    planner.put("urgent", shape="x", tokens=3, deadline=10)
    now.now = 7.99
    assert planner.next_wake() == 8
    assert planner.take() is None
    now.now = 8
    batch = planner.take()
    assert batch.reason == "deadline"
    assert batch.values == ("older", "urgent")
    assert planner.next_wake() is None


def test_expired_requests_are_never_dispatched_or_counted_against_capacity():
    now = Clock()
    expired = []
    planner = Planner(Limits(max_pending=2), clock=now, on_expire=expired.append)
    first = planner.put(0, shape="a", tokens=1, deadline=1)
    second = planner.put(1, shape="b", tokens=2, deadline=2)
    now.now = 1
    planner.put(2, shape="c", tokens=1)
    assert expired == [first]
    now.now = 2
    assert planner.take(force=True).values == (2,)
    assert expired == [first, second]
    with pytest.raises(DeadlineExceeded):
        planner.put(3, shape="c", tokens=1, deadline=2)
