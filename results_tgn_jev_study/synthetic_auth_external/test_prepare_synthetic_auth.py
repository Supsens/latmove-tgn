from datetime import datetime
import random

import numpy as np
from latmove_tgn.contracts import AuthEvent
from latmove_tgn.features.causal_features import FeatureVocabulary, calculate_features
from prepare_synthetic_auth import AUTH, LOGON, Event, causal_features, split_name


def test_exact_vocabulary_and_atomic_timestamp_history():
    rows = [
        Event(1, 0, "user", "source", "dest", "Kerberos", "Network", False, 0),
        Event(2, 0, "user", "source", "dest", "ntlm", "remoteinteractive", True, 1),
        Event(3, 1, "different", "source", "dest", "unknown", "Service", True, 0),
        Event(4, 3601, "different", "source", "other", "Kerberos", "Interactive", True, 0),
    ]
    features = [tuple(row) for row in causal_features(rows)]
    assert features[0] == (0., -1., -1., 0., 0., 0., 2., 5., 0., 1., -1.)
    assert features[1] == (0., -1., -1., 0., 0., 0., 12., 8., 0., 0., -1.)
    assert features[2] == (2., 1., 1., 1., 1., .5, 0., 9., 0., 0., 1.)
    assert features[3] == (0., 3600., -1., 1., 0., 1/3, 2., 4., 0., 0., -1.)


def test_publisher_test_partition_and_frozen_development_cutoff():
    assert split_name(datetime(2026, 5, 12, 23, 59, 59)) == "train"
    assert split_name(datetime(2026, 5, 13)) == "validation"
    assert split_name(datetime(2026, 5, 15, 23, 59, 59)) == "validation"
    assert split_name(datetime(2026, 5, 16)) == "test"


def test_causal_features_agree_with_project_reference_on_outdated_and_tied_edges():
    chooser = random.Random(322)
    events = []
    time = 0
    for event_id in range(200):
        time += chooser.choice((0, 0, 1, 333, 3_601))
        events.append(Event(event_id, time, "u", chooser.choice(("s", "d", "z")),
                            chooser.choice(("s", "d", "z")), chooser.choice(("kerberos", "ntlm")),
                            chooser.choice(("network", "interactive")), bool(chooser.randrange(2)), 0))
    references = [AuthEvent(e.event_id, e.timestamp, e.source_user, e.source_host, e.destination_host,
                            e.authentication_type, e.logon_type, e.success, e.label) for e in events]
    expected = calculate_features(references, FeatureVocabulary(AUTH, LOGON))
    np.testing.assert_array_equal(np.asarray(list(causal_features(events))), expected)
