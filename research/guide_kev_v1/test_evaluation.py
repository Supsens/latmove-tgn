import hashlib
import json

import polars as pl
import pytest

from research.guide_org_v1.features import split_for

OLD = ("logistic", "static_xgb", "history_xgb", "static_mlp", "temporal_gnn")
NEW = ("kev_released", "kev_lanl_head", "kev_guide_readout", "exact_logistic", "kev_plus_exact")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def put(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")


def get(path):
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture
def case(tmp_path):
    sites = [str(i) for i in range(100) if split_for(str(i)) == "test"][:2]
    orgs = [sites[0], sites[0], sites[1], sites[1], sites[1]]
    inc = ["a", "b", "c", "d", "e"]
    base, work = tmp_path / "baseline", tmp_path / "fits"
    base.mkdir()
    work.mkdir()
    source = tmp_path / "source.parquet"
    pl.DataFrame(
        {
            "OrgId": orgs,
            "IncidentId": inc,
            "IncidentGrade": [
                "TruePositive",
                "FalsePositive",
                "TruePositive",
                "BenignPositive",
                "",
            ],
        }
    ).write_parquet(source)
    keys = pl.DataFrame(
        {
            "org": orgs,
            "incident": inc,
            "decision_time": [1, 2, 3, 4, 5],
            "lateral": [False, True, False, True, False],
        }
    )
    baseline_scores = work / "predictions.parquet"
    keys.with_columns(pl.lit(0.5).alias(arm) for arm in OLD).write_parquet(baseline_scores)
    common = dict(
        input_sha256=digest(source),
        predictions_sha256=digest(baseline_scores),
        observations_scored=5,
    )
    put(work / "prediction-lock.json", common)
    put(base / "receipt.json", dict(common, work_directory=str(work)))
    score_path, lock_path = tmp_path / "predictions.parquet", tmp_path / "prediction-lock.json"
    keys.with_columns(
        pl.Series(arm, [0.95, 0.05, 0.8, 0.85, 1.0] if arm == "kev_guide_readout" else [0.5] * 5)
        for arm in NEW
    ).reverse().write_parquet(score_path)
    put(
        lock_path,
        dict(
            input_sha256=digest(source),
            predictions_sha256=digest(score_path),
            baseline_predictions_sha256=digest(baseline_scores),
            primary_arm="kev_guide_readout",
        ),
    )
    return source, base, score_path, lock_path, tmp_path / "out"


def run_eval(case):
    from research.guide_kev_v1 import evaluation

    return evaluation.evaluate_followup(*case)


def test_matches_locked_keys_not_row_position_and_resamples_whole_sites(case):
    result = run_eval(case)
    out = case[-1]
    assert get(out / "evaluation.json") == result
    assert result["test_observations"] == 5 and result["test_ineligible"] == 1
    assert result["test_observed_organizations"] == 2
    assert result["incidents"] == 4 and result["positives"] == 2
    assert result["primary_arm"] == "kev_guide_readout"
    rows = pl.read_csv(out / "comparison.csv")
    assert set(rows["arm"]) == set(OLD + NEW)
    assert rows["incidents"].to_list() == [4] * 10
    assert rows.filter(pl.col("arm") == "kev_guide_readout")["ap"][0] == pytest.approx(5 / 6)
    contrasts = pl.read_csv(out / "kev_contrasts.csv").to_dicts()
    assert contrasts == result["kev_contrasts"]
    assert {(r["left"], r["right"]) for r in contrasts} == {
        ("kev_guide_readout", b) for b in ("logistic", "exact_logistic", "kev_released")
    }
    for row in contrasts:
        assert row["estimate"] == pytest.approx(1 / 3)
        assert row["ci_lower"] == pytest.approx(0) and row["ci_upper"] == pytest.approx(0.5)
        assert row["organizations"] == 2 and row["valid_draws"] == row["draws"] == 500
        assert row["seed"] == 20261125
    with pytest.raises(FileExistsError):
        run_eval(case)


def test_binary_integer_scores_have_same_orientation_in_point_and_bootstrap(case):
    _, _, scores, lock, _ = case
    table = pl.read_parquet(scores).with_columns(
        kev_guide_readout=pl.col("incident").is_in(["a", "c"]).cast(pl.UInt8)
    )
    table.write_parquet(scores)
    put(lock, get(lock) | {"predictions_sha256": digest(scores)})
    result = run_eval(case)
    contrast = result["kev_contrasts"][0]
    assert [contrast[field] for field in ("estimate", "ci_lower", "ci_upper")] == [0.5] * 3


@pytest.mark.parametrize(
    "fault",
    [
        "missing",
        "extra",
        "substituted",
        "duplicate",
        "time",
        "lateral",
        "forbidden",
        "bad_score",
    ],
)
def test_bad_locked_scores_rejected_before_grade_access(case, fault):
    source, base, scores, lock, out = case
    table = pl.read_parquet(scores)
    bad = {
        "missing": table.slice(1),  # The unlabeled row is still mandatory.
        "extra": pl.concat([table, table.head(1).with_columns(incident=pl.lit("extra"))]),
        "substituted": table.with_columns(incident=pl.col("incident").replace("e", "extra")),
        "duplicate": table.with_columns(incident=pl.col("incident").replace("e", "d")),
        "time": table.with_columns(decision_time=pl.col("decision_time") + 1),
        "lateral": table.with_columns(lateral=~pl.col("lateral")),
        "forbidden": table.with_columns(IncidentGrade=pl.lit("FalsePositive")),
        "bad_score": table.with_columns(kev_released=pl.lit(float("nan"))),
    }[fault]
    bad.write_parquet(scores)
    # Deliberately unreadable grades, with consistent file hashes: grade access before
    # structural checks would raise a Parquet error rather than the intended rejection.
    source.write_bytes(b"no grades may be read in this test")
    for path in (lock, base / "receipt.json", base.parent / "fits" / "prediction-lock.json"):
        fields = get(path) | dict(input_sha256=digest(source))
        if path == lock:
            fields["predictions_sha256"] = digest(scores)
        put(path, fields)
    with pytest.raises(ValueError):
        run_eval(case)
    assert not (out / "evaluation.json").exists()


@pytest.mark.parametrize("fault", ["scores", "source", "baseline", "lock", "primary"])
def test_reject_tampered_artifacts_and_non_kev_primary(case, fault):
    source, base, scores, lock, out = case
    if fault in ("scores", "source", "baseline"):
        target = {
            "scores": scores,
            "source": source,
            "baseline": base.parent / "fits" / "predictions.parquet",
        }[fault]
        target.write_bytes(target.read_bytes() + b"changed")
    else:
        key, value = (
            ("baseline_predictions_sha256", "0" * 64)
            if fault == "lock"
            else ("primary_arm", "exact_logistic")
        )
        put(lock, get(lock) | {key: value})
    with pytest.raises(ValueError):
        run_eval(case)
    assert not (out / "comparison.csv").exists()
