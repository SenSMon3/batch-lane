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
