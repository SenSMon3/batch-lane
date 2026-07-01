import math

import pytest

from batch_lane import Limits


@pytest.mark.parametrize(
    "field",
    [
        "max_batch_size",
        "max_padded_tokens",
        "max_pending",
        "max_concurrent_batches",
    ],
)
@pytest.mark.parametrize("invalid", [0, -1, 0.5, True])
def test_counts_must_be_positive_integers(field, invalid):
    with pytest.raises(ValueError, match=field):
        Limits(**{field: invalid})


@pytest.mark.parametrize("value", [-1, math.inf, math.nan, False, "0.5"])
def test_time_budgets_allow_zero_and_reject_bad_numbers(value):
    assert Limits(max_wait_s=0).max_wait_s == 0
    with pytest.raises(ValueError):
        Limits(deadline_margin_s=value)
