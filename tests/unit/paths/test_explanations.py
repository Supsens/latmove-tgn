from latmove_tgn.paths.explanations import explain_edge


def test_explanations_use_only_supplied_observable_features() -> None:
    reasons = explain_edge(
        {
            "pair_count": 0.0,
            "source_fan_out": 7.0,
            "pair_recency": 12.0,
            "source_failure_rate": 0.4,
        }
    )
    assert {reason.code for reason in reasons} == {
        "new_host_pair",
        "elevated_fan_out",
        "rapid_repeat",
        "elevated_failure_rate",
    }
    assert all(reason.evidence for reason in reasons)
