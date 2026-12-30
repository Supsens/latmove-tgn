"""Locked design tests using synthetic scores unrelated to either held-out cohort."""
import numpy as np
import polars as pl
import pytest


def frame(start, times):
    n = len(times)
    i = np.arange(start, start+n)
    return pl.DataFrame({"event_id": i, "timestamp": times, "label": i % 2,
        "lr": ((i%5)+1)/8, "tgn": np.full(n, 0.4), "xgb": ((i%3)+1)/5})


def samples():
    return frame(0,[0,1,2,3,4,5,6,7,7,7,8,9]), frame(12,[10,11,86401,86402,172800,172801])


def test_tie_boundary_and_constant_standardization():
    from .experiment import fit_scores
    val, test = samples()
    models, coefs, split = fit_scores(val, test)
    assert split["fit_events"] == 7 and split["suffix_events"] == 5
    assert split["fit_last_second"] == 6 and split["suffix_first_second"] == 7
    assert len(models) == 7 and len(coefs) == 8
    assert np.array_equal(models["raw_xgb"][1], test["xgb"].to_numpy())
    term = next(r for r in coefs if r["arm"]=="meta_lr_tgn" and r["feature"]=="tgn")
    assert term["prefix_scale_used"] == 1 and abs(term["coefficient"]) < 1e-12
    term = next(r for r in coefs if r["arm"]=="meta_lr" and r["feature"]=="lr")
    p=val["lr"].to_numpy()[:7]
    assert term["prefix_mean_logit"] == pytest.approx(np.log(p/(1-p)).mean())


def test_scores_coefficients_and_transform_do_not_use_test_or_suffix_labels():
    from .experiment import fit_scores
    v,t = samples()
    a,ca,_=fit_scores(v,t)
    b,cb,_=fit_scores(v.with_columns(pl.when(pl.col("timestamp")>=7).then(1-pl.col("label"))
                    .otherwise(pl.col("label")).alias("label")),t.with_columns(pl.col("label").reverse()))
    assert ca == cb
    for name in a:
        np.testing.assert_array_equal(a[name][0], b[name][0])
        np.testing.assert_array_equal(a[name][1], b[name][1])
    # Changes in held-out score distributions must not affect fitted state or a shared query row.
    c,cc,_=fit_scores(v, t.with_columns(pl.when(pl.col("event_id")==12).then(pl.col("xgb"))
                          .otherwise(0.999).alias("xgb")))
    assert ca == cc
    assert all(a[name][1][0] == c[name][1][0] for name in a)


def test_scores_are_finite_at_probability_endpoints_and_missing_meta_is_not_refit():
    from .experiment import fit_scores
    v,t = samples()
    models,coefs,_=fit_scores(v.with_columns((pl.col("event_id")%2).cast(pl.Float64).alias("lr")),t)
    assert np.isfinite(models["meta_lr"][1]).all()
    models,coefs,_=fit_scores(v.with_columns(pl.when(pl.col("timestamp")<7).then(0)
                            .otherwise(pl.col("label")).alias("label")),t)
    assert len(models)==7 and len(coefs)==0
    assert all((value is None) == key.startswith("meta_") for key,value in models.items())


def test_missing_scores_clock_overlap_or_duplicate_events_fail_closed():
    from .experiment import fit_scores
    v,t=samples()
    for invalid,query in [(v.drop("tgn"),t),(v.reverse(),t),(v,t.with_columns(pl.lit(0).alias("timestamp"))),
                           (v,t.with_columns(pl.lit(0).alias("event_id"))),
                           (v,t.with_columns(pl.lit(float("inf")).alias("lr")))]:
        with pytest.raises(ValueError):
            fit_scores(invalid,query)


def test_suffix_threshold_ties_and_primary_delta_and_undefined_days():
    from .experiment import evaluate_arm, paired_contrast
    suffix=np.r_[np.full(2,.9), np.full(998,.1)]
    labels=np.array([1,0,0,1,0,0]); times=np.array([1,1,86400,86400,172800,172800])
    left=np.array([1,.4,.1,.9,0,.1]); right=np.array([.4,1,.9,.2,0,.1])
    row=evaluate_arm(suffix,left,labels)
    assert (row["suffix_cap"],row["suffix_alerts"],row["threshold_rule"]) == (1,0,"strict")
    assert (row["test_alerts"],row["tp"],row["fp"],row["fn"]) == (1,1,0,1)
    assert row["test_AP"] == 1.0
    c,days=paired_contrast("primary","left","right",left,right,labels,times)
    assert c["delta_AP"] == pytest.approx(1-(1/3+2/4)/2)
    assert c["days_positive"]==2 and c["days_undefined"]==1
    assert [r["delta_AP"] for r in days] == [.5,.5,None]
    assert c["defined_draws"] + c["undefined_draws"] == 500


def test_existing_output_is_refused_before_loading(tmp_path):
    from .experiment import run
    with pytest.raises(FileExistsError):
        run(tmp_path)
