from latmove_tgn.training.hard_negative_sampling import PlausibleNegativeSampler


def _sampler(hard_rate: float = 0.5, seed: int = 7) -> PlausibleNegativeSampler:
    sampler = PlausibleNegativeSampler(seed, hard_rate)
    sampler.observe_edges(
        (
            ("C1", "C2"),
            ("C2", "C3"),
            ("D1", "C9"),
        )
    )
    return sampler


def test_hard_pool_is_the_two_hop_shape_only() -> None:
    sampler = _sampler(hard_rate=1.0)
    assert sampler._hard_candidates("C1", "C2") == ["C3"]
    samples = {sampler.sample("C1", "C2", 1)[0] for _ in range(50)}
    assert samples == {"C3"}


def test_uniform_rate_can_reach_isolated_nodes() -> None:
    sampler = _sampler(hard_rate=0.0)
    samples = {sampler.sample("C1", "C2", 1)[0] for _ in range(200)}
    assert "C9" in samples
    assert "D1" in samples
    assert samples <= {"C3", "D1", "C9"}


def test_sampler_never_leaks_true_self_or_observed_edges() -> None:
    sampler = _sampler(hard_rate=0.5)
    for _ in range(200):
        for negative in sampler.sample("C1", "C2", 3):
            assert negative != "C2"
            assert negative != "C1"
            assert ("C1", negative) not in sampler.seen_edges


def test_sampler_is_deterministic_for_a_seed() -> None:
    first = _sampler(seed=11)
    second = _sampler(seed=11)
    assert [first.sample("C1", "C2", 3) for _ in range(10)] == [
        second.sample("C1", "C2", 3) for _ in range(10)
    ]


def test_empty_pools_raise() -> None:
    sampler = PlausibleNegativeSampler(7, 0.5)
    try:
        sampler.sample("C1", "C2", 1)
    except ValueError as error:
        assert "no eligible negative destinations" in str(error)
    else:  # pragma: no cover - explicit failure path
        raise AssertionError("empty sampler did not raise")
