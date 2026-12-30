"""Integration guardrails for the separate Kev follow-up."""

import json

import pytest

from research.guide_kev_v1 import run


def test_refuse_mismatched_representation_cache_before_fitting(tmp_path):
    prep = {"states.parquet": "good"}
    enc = {"states_sha256": "other", "representations_sha256": "irrelevant"}
    (tmp_path / "encoder.json").write_text(json.dumps(enc))
    with pytest.raises(ValueError, match="states"):
        run.check_encoder(tmp_path, prep)


def test_published_baseline_changes_cannot_pass_silently():
    with pytest.raises(ValueError, match="baseline"):
        run.check_baseline(
            [{"arm": "logistic", "ap": 0.55}], {"comparison": [{"arm": "logistic", "ap": 0.5}]}
        )
