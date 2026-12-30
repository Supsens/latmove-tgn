from pathlib import Path

import pytest

from latmove_tgn.config import SplitConfig
from latmove_tgn.contracts import AuthEvent
from latmove_tgn.data.lanl_parser import iter_auth_events
from latmove_tgn.data.splits import assign_split, group_atomic_batches


def test_split_boundaries_are_half_open() -> None:
    config = SplitConfig(train_end=20, validation_end=30)
    assert assign_split(19, config) == "train"
    assert assign_split(20, config) == "validation"
    assert assign_split(29, config) == "validation"
    assert assign_split(30, config) == "test"


def test_equal_timestamps_stay_in_one_batch() -> None:
    events = iter_auth_events(Path("data/fixtures/auth_small.txt"))
    batches = list(group_atomic_batches(events))
    batch_at_20 = next(batch for batch in batches if batch.timestamp == 20)
    assert batch_at_20.event_ids == (2, 3)


def test_decreasing_timestamp_fails_closed() -> None:
    events = (
        AuthEvent(0, 20, "U1", "C1", "C2", "NTLM", "Network", True),
        AuthEvent(1, 19, "U1", "C2", "C3", "NTLM", "Network", True),
    )
    with pytest.raises(ValueError, match="out of order"):
        list(group_atomic_batches(events))
