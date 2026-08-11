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


def test_sampler_excludes_historically_seen_directed_edges() -> None:
    sampler = TemporalNegativeSampler(seed=42)
    sampler.observe_edges((("C1", "C2"), ("C2", "C3"), ("C4", "C4")))

    assert sampler.sample("C1", "C3", 8) == ("C4",) * 8


def test_seen_edge_exclusion_is_directed() -> None:
    sampler = TemporalNegativeSampler(seed=42)
    sampler.observe_edges((("C2", "C1"), ("C1", "C4"), ("C3", "C3")))

    assert sampler.sample("C1", "C3", 8) == ("C2",) * 8


def test_sampling_is_deterministic_and_does_not_observe_partial_batch() -> None:
    first = TemporalNegativeSampler(seed=19)
    second = TemporalNegativeSampler(seed=19)
    history = (("C1", "C2"), ("C2", "C3"), ("C4", "C4"))
    current_batch = (("C1", "C3"), ("C2", "C4"))
    for sampler in (first, second):
        sampler.observe_edges(history)

    first_before = (first.seen_nodes.copy(), first.seen_edges.copy())
    first_samples = tuple(
        first.sample(source, destination, 1)[0]
        for source, destination in current_batch
    )
    second_samples = tuple(
        second.sample(source, destination, 1)[0]
        for source, destination in current_batch
    )

    assert first_samples == second_samples
    assert (first.seen_nodes, first.seen_edges) == first_before
    first.observe_edges(current_batch)
    assert first.seen_edges == {*history, *current_batch}
