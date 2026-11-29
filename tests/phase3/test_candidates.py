import pytest

from latmove_tgn.phase3 import candidates as c


def test_proposals_keep_rare_bridge_and_reject_forks_cycles_ties_and_other_sites():
    e = c.Edge
    edges = [
        e("alpha", "tied", "B", "Y", 1, 1),
        e("alpha", "first", "A", "B", 1, 1),
        e("alpha", "other-order", "B", "Z", 2, 1),
        e("alpha", "fork", "A", "X", 2, 2),
        e("alpha", "bridge", "B", "C", 2, 2),
        e("beta", "other-site", "C", "D", 3, 3),
        e("alpha", "tail", "C", "D", 3, 3),
        e("alpha", "cycle", "C", "A", 3, 3),
        e("alpha", "failed", "C", "E", 3, 3, "failed_auth"),
    ]
    inventory = c.propose(edges)
    routes = {p.indices: p.hosts for p in inventory.paths}
    assert routes == {
        (1, 4): ("A", "B", "C"), (4, 6): ("B", "C", "D"),
        (1, 4, 6): ("A", "B", "C", "D"), (4, 7): ("B", "C", "A"),
    }
    assert c.rank_paths(edges[:5], c.propose(edges[:5]).paths, [0.99, 0.99, 0.99, 0.99, 0.001],
                        [0]).ranked[0].score == 0.001


def test_beam_prefers_linked_session_before_elapsed_and_reports_pruning():
    e = c.Edge
    edges = [
        e("site", "longer-linked", "A", "B", 1, 1, session="s"),
        e("site", "shorter-unlinked", "D", "B", 2, 2),
        e("site", "end", "B", "C", 3, 3, session="s"),
    ]
    inventory = c.propose(edges, c.Policy(beam=1))
    assert [p.indices for p in inventory.paths] == [(0, 2)]
    assert (inventory.attempted[2], inventory.retained[2], inventory.pruned[2]) == (2, 1, 1)
    assert c.propose([edges[2], e("site", "tomorrow", "C", "Q", 86404, 86404)]).paths == []


def test_existing_proposals_and_tied_rarity_do_not_change_after_future_input():
    e = c.Edge
    initial = [e("site", "one", "A", "B", 0, 0), e("site", "two", "A", "B", 0, 0),
               e("site", "three", "B", "C", 1, 1), e("site", "four", "A", "B", 1, 1)]
    after = [*initial, e("site", "later", "C", "D", 2, 2)]
    assert c.rarity_scores(initial) == [1, 1, 1, 1 / 3]
    assert c.rarity_scores(after)[:len(initial)] == c.rarity_scores(initial)
    assert [p for p in c.propose(after).paths if max(p.indices) < len(initial)] == c.propose(initial).paths


def test_review_deduplicates_route_per_shift_prefers_best_version_and_keeps_silent_shifts():
    e = c.Edge
    edges = [e("s", "one", "A", "B", 1, 1), e("s", "better", "A", "B", 2, 2),
             e("s", "tail", "B", "C", 3, 3), e("s", "other", "B", "D", 4, 4)]
    result = c.rank_paths(edges, c.propose(edges).paths, [.2, .9, .8, .9], [0, 28800], budget=1)
    assert [(p.path.indices, p.rank, p.reviewed) for p in result.ranked] == [
        ((1, 3), 1, True), ((1, 2), 2, False)]
    assert [(s["ranked_routes"], s["reviews"]) for s in result.workload] == [(2, 1), (0, 0)]
    with pytest.raises(ValueError):
        c.rank_paths(edges, c.propose(edges).paths, [.5] * 4, [28800])
