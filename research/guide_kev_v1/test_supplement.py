import numpy as np


def test_identical_rankings_give_zero_paired_difference_in_every_site_draw():
    from research.guide_kev_v1.supplement import paired

    s = np.array([0.8, 0.1, 0.4, 0.5, 0.6, 0.7])
    r = paired(np.array([1, 0, 1, 0, 0, 1]), np.array(["a", "a", "b", "b", "c", "c"]), s, s)
    assert (r["estimate"], r["ci_lower"], r["ci_upper"], r["valid_draws"]) == (0, 0, 0, 500)
