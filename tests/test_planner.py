import pytest

from batch_lane import Limits, Planner, QueueFull


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def test_each_compatible_shape_has_its_own_bounded_queue():
    now = Clock()
    planner = Planner(Limits(max_pending=3), clock=now)
    a = planner.put("first", shape=("encoder", "f32"), tokens=1)
    now.now = 1
    planner.put("second", shape=("encoder", "i64"), tokens=3)
    b = planner.put("third", shape=("encoder", "f32"), tokens=2)
    assert planner.depths() == {("encoder", "f32"): 2, ("encoder", "i64"): 1}
    assert a.entered == 0 and b.entered == 1
    with pytest.raises(QueueFull):
        planner.put("full", shape="new", tokens=1)
    assert len(planner) == 3


@pytest.mark.parametrize("tokens", [0, -1, True, 2.5, 5])
def test_reject_unbatchable_rows_before_consuming_capacity(tokens):
    planner = Planner(Limits(max_padded_tokens=4))
    with pytest.raises(ValueError):
        planner.put(None, shape="x", tokens=tokens)
    assert not planner.depths()


def test_longer_row_retroactively_increases_padding_cost():
    planner = Planner(Limits(max_padded_tokens=12))
    for length in (2, 3, 6, 1):
        planner.put(length, shape="a", tokens=length)
    batch = planner.take()
    assert batch.values == (2, 3)
    assert batch.width == 3
    assert batch.padded_tokens == 6 and batch.useful_tokens == 5
    assert batch.reason == "tokens"
    assert planner.take().values == (6, 1)
    assert len(planner) == 0


def test_full_shape_runs_without_waiting_for_a_different_shape():
    planner = Planner(Limits(max_batch_size=2))
    for shape in ("a", "b", "b"):
        planner.put(shape, shape=shape, tokens=1)
    batch = planner.take()
    assert batch.shape == "b" and batch.reason == "size"
    assert planner.take() is None
    assert planner.take(force=True).values == ("a",)


def test_hot_shape_cannot_starve_another_ready_queue():
    planner = Planner(Limits(max_batch_size=2))
    for index, shape in enumerate("aaaaaabbcc"):
        planner.put(index, shape=shape, tokens=1)
    assert [planner.take().values for _ in range(5)] == [
        (0, 1),
        (6, 7),
        (8, 9),
        (2, 3),
        (4, 5),
    ]


def test_later_arrivals_cannot_postpone_the_oldest_wait_boundary():
    now = Clock()
    planner = Planner(Limits(max_wait_s=1), clock=now)
    assert planner.next_wake() is None
    planner.put(1, shape="x", tokens=1)
    now.now = 0.99
    planner.put(2, shape="x", tokens=1)
    assert planner.take() is None and planner.next_wake() == 1
    now.now = 1
    batch = planner.take()
    assert batch.reason == "wait" and batch.started == 1
    assert batch.values == (1, 2)
    assert planner.next_wake() is None


def test_cancel_returns_capacity_and_moves_the_head_timer():
    now = Clock()
    planner = Planner(Limits(max_pending=2, max_wait_s=1), clock=now)
    first = planner.put(object(), shape=None, tokens=8)
    now.now = 1
    second = planner.put(object(), shape=None, tokens=2)
    assert planner.discard(first.id) is first
    assert planner.discard(first.id) is None
    assert planner.next_wake() == 2
    third = planner.put(object(), shape=None, tokens=4)
    planner.discard(third.id)
    planner.discard(second.id)
    assert not planner and planner.depths() == {}
