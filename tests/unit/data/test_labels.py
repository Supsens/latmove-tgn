from dataclasses import replace
from pathlib import Path

import pytest

from latmove_tgn.data.labels import attach_labels, event_key
from latmove_tgn.data.lanl_parser import iter_auth_events, read_redteam_keys

FIXTURES = Path("data/fixtures")


def test_exact_label_join_preserves_rows() -> None:
    events = list(iter_auth_events(FIXTURES / "auth_small.txt"))
    keys = read_redteam_keys(FIXTURES / "redteam_small.txt")
    labelled, report = attach_labels(events, keys)
    assert len(labelled) == len(events)
    assert sum(event.label for event in labelled) == 2
    assert report.unmatched_keys == ()
    assert report.duplicate_matches == ()


def test_nearby_event_is_not_labelled() -> None:
    event = list(iter_auth_events(FIXTURES / "auth_small.txt"))[2]
    changed = replace(event, timestamp=21)
    assert event_key(changed) not in read_redteam_keys(FIXTURES / "redteam_small.txt")


def test_duplicate_auth_match_fails_closed() -> None:
    events = list(iter_auth_events(FIXTURES / "auth_small.txt"))
    keys = read_redteam_keys(FIXTURES / "redteam_small.txt")
    duplicate = replace(events[2], event_id=99)
    with pytest.raises(ValueError, match="more than one"):
        attach_labels([*events, duplicate], keys)


def test_unmatched_redteam_key_fails_closed() -> None:
    events = list(iter_auth_events(FIXTURES / "auth_small.txt"))
    keys = {*read_redteam_keys(FIXTURES / "redteam_small.txt"), (99, "U9", "C9", "C10")}
    with pytest.raises(ValueError, match="did not match"):
        attach_labels(events, keys)
