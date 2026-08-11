from latmove_tgn.config import PathConfig
from latmove_tgn.contracts import AlertEdge
from latmove_tgn.paths.builder import build_paths


def edge(
    event_id: str,
    timestamp: int,
    source: str,
    destination: str,
    score: float = 0.9,
) -> AlertEdge:
    return AlertEdge(event_id, timestamp, source, destination, score, 0.7)


def config(max_gap: int = 10, min_hops: int = 2, max_hops: int = 5) -> PathConfig:
    return PathConfig(
        edge_threshold=0.7,
        max_gap_seconds=max_gap,
        min_hops=min_hops,
        max_hops=max_hops,
        beam_width=20,
    )


def test_connected_alerts_form_one_maximal_ordered_path() -> None:
    paths = build_paths(
        (
            edge("e1", 10, "A", "B", 0.8),
            edge("e2", 20, "B", "C", 0.9),
            edge("e3", 30, "C", "D", 0.95),
        ),
        config(),
    )
    assert [path.event_ids for path in paths] == [("e1", "e2", "e3")]
    assert paths[0].nodes == ("A", "B", "C", "D")


def test_disconnected_and_reverse_edges_never_join() -> None:
    paths = build_paths(
        (
            edge("e1", 10, "A", "B"),
            edge("e2", 15, "X", "Y"),
            edge("e3", 20, "C", "B"),
        ),
        config(),
    )
    assert paths == []


def test_gap_boundary_is_inclusive_and_larger_gap_is_rejected() -> None:
    accepted = build_paths(
        (edge("e1", 10, "A", "B"), edge("e2", 20, "B", "C")),
        config(max_gap=10),
    )
    rejected = build_paths(
        (edge("e1", 10, "A", "B"), edge("e2", 21, "B", "C")),
        config(max_gap=10),
    )
    assert len(accepted) == 1
    assert rejected == []


def test_equal_timestamps_and_cycles_are_rejected() -> None:
    equal_time = build_paths(
        (edge("e1", 10, "A", "B"), edge("e2", 10, "B", "C")),
        config(),
    )
    cycle = build_paths(
        (edge("e1", 10, "A", "B"), edge("e2", 20, "B", "A")),
        config(),
    )
    assert equal_time == []
    assert cycle == []


def test_hop_bounds_and_prefix_deduplication() -> None:
    alerts = tuple(
        edge(f"e{index}", index * 10, source, destination)
        for index, (source, destination) in enumerate(
            (("A", "B"), ("B", "C"), ("C", "D"), ("D", "E"), ("E", "F"), ("F", "G")),
            start=1,
        )
    )
    paths = build_paths(alerts, config(max_hops=5))
    assert all(2 <= len(path.edges) <= 5 for path in paths)
    assert ("e1", "e2") not in {path.event_ids for path in paths}
    assert ("e1", "e2", "e3", "e4", "e5") in {
        path.event_ids for path in paths
    }
