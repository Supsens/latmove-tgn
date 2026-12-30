from pathlib import Path

import numpy as np

from latmove_tgn.data.lanl_parser import iter_auth_events
from latmove_tgn.data.splits import group_atomic_batches
from latmove_tgn.features.causal_features import (
    FEATURE_INDEX,
    CausalFeatureState,
    FeatureVocabulary,
    calculate_features,
)


def fixture_events():
    return tuple(iter_auth_events(Path("data/fixtures/auth_small.txt")))


def test_future_events_cannot_change_past_features() -> None:
    events = fixture_events()
    vocabulary = FeatureVocabulary.fit(events[:1])
    prefix = calculate_features(events[:3], vocabulary)
    full = calculate_features(events, vocabulary)
    np.testing.assert_allclose(prefix, full[:3])


def test_equal_timestamp_events_do_not_observe_each_other() -> None:
    events = fixture_events()
    batch = next(batch for batch in group_atomic_batches(events) if batch.timestamp == 20)
    state = CausalFeatureState(FeatureVocabulary.fit(events[:1]))
    before = state.snapshot()
    features = state.transform(batch)
    assert state.snapshot() == before
    assert features[:, FEATURE_INDEX["pair_count"]].tolist() == [0.0, 0.0]
    state.observe(batch)
    assert state.total_events == 2


def test_repeated_pair_uses_only_previous_count() -> None:
    events = fixture_events()
    first = events[0]
    repeated = first.__class__(
        event_id=99,
        timestamp=11,
        source_user=first.source_user,
        source_host=first.source_host,
        destination_host=first.destination_host,
        authentication_type=first.authentication_type,
        logon_type=first.logon_type,
        success=first.success,
    )
    vocabulary = FeatureVocabulary.fit((first,))
    features = calculate_features((first, repeated), vocabulary)
    assert features[:, FEATURE_INDEX["pair_count"]].tolist() == [0.0, 1.0]


def test_unseen_categories_use_zero_id() -> None:
    events = fixture_events()
    vocabulary = FeatureVocabulary.fit(events[:1])
    features = calculate_features((events[2],), vocabulary)
    assert features[0, FEATURE_INDEX["authentication_type_id"]] == 0.0
