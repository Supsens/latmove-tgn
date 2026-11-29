import pytest

from latmove_tgn.contracts import AuthEvent, EventBatch
from latmove_tgn.features.causal_features import FEATURE_INDEX, FeatureVocabulary
from latmove_tgn.features.counterfactual_auth import AuthTrainingHistory


def event(event_id: int, timestamp: int, src: str, dst: str) -> AuthEvent:
    return AuthEvent(event_id, timestamp, "u", src, dst, "NTLM", "Network", True)


def test_destination_and_pair_history_come_from_the_corrupted_edge() -> None:
    history = AuthTrainingHistory(FeatureVocabulary({"NTLM": 1}, {"Network": 1}))
    history.observe(EventBatch((event(1, 1, "A", "B"), event(2, 1, "D", "B"))))
    history.observe(EventBatch((event(3, 2, "D", "C"),)))
    current = EventBatch((event(4, 4, "A", "B"),))

    rows = history.features(current, ("C",))

    assert rows[0, FEATURE_INDEX["pair_count"]] == 0
    assert rows[0, FEATURE_INDEX["pair_recency"]] == -1
    assert rows[0, FEATURE_INDEX["destination_recency"]] == 2
    assert rows[0, FEATURE_INDEX["destination_fan_in"]] == 1
    assert rows[0, FEATURE_INDEX["source_recency"]] == 3
    history.observe(current)
    later = EventBatch((event(5, 5, "A", "C"),))
    assert history.features(later, ("C",))[0, FEATURE_INDEX["pair_count"]] == 0
    assert history.features(later, ("B",))[0, FEATURE_INDEX["pair_count"]] == 2


def test_scoring_rejects_history_from_same_timestamp() -> None:
    history = AuthTrainingHistory(FeatureVocabulary({}, {}))
    current = EventBatch((event(1, 1, "A", "B"),))
    history.observe(current)
    with pytest.raises(ValueError, match="strictly before"):
        history.features(current, ("C",))
