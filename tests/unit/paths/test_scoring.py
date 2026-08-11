import math

import pytest

from latmove_tgn.paths.scoring import (
    arithmetic_path_score,
    geometric_path_score,
    maximum_path_score,
)


def test_path_scores_match_hand_calculation() -> None:
    scores = (0.25, 1.0)
    assert geometric_path_score(scores) == pytest.approx(0.5)
    assert arithmetic_path_score(scores) == pytest.approx(0.625)
    assert maximum_path_score(scores) == pytest.approx(1.0)


def test_path_score_rejects_non_finite_values() -> None:
    with pytest.raises(ValueError, match="finite"):
        geometric_path_score((0.8, math.nan))
