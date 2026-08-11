import pytest

from latmove_tgn.training.negative_sampling import TemporalNegativeSampler


def test_sampler_excludes_true_destination_self_and_future_nodes() -> None:
    sampler = TemporalNegativeSampler(seed=42, exclude_self_loops=True)
    sampler.observe_nodes(("C1", "C2", "C3"))
    negatives = sampler.sample("C1", "C2", count=16)
    assert negatives == ("C3",) * 16
    assert "C_future" not in negatives


def test_sampler_is_reproducible_for_fixed_seed() -> None:
    first = TemporalNegativeSampler(seed=7)
    second = TemporalNegativeSampler(seed=7)
    for sampler in (first, second):
        sampler.observe_nodes(("C1", "C2", "C3", "C4"))
    assert first.sample("C1", "C2", 20) == second.sample("C1", "C2", 20)


def test_nodes_become_eligible_only_after_observe() -> None:
    sampler = TemporalNegativeSampler(seed=42)
    sampler.observe_nodes(("C1", "C2"))
    with pytest.raises(ValueError, match="eligible"):
        sampler.sample("C1", "C2", 1)
    sampler.observe_nodes(("C3",))
    assert sampler.sample("C1", "C2", 1) == ("C3",)
