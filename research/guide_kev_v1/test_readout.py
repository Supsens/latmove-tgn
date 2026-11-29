"""Synthetic-only regression checks for frozen GUIDE readouts."""

from pathlib import Path

import joblib
import numpy as np
import pytest
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score


def fit(out_dir, **kw):
    from research.guide_kev_v1.readout import fit_readouts

    return fit_readouts(out_dir=out_dir, **kw)


def fixture():
    return dict(
        embedding=np.array([[1, 0], [2, 1], [-1, 1], [0, 2], [3, -1]], dtype=np.float32),
        numeric_records=[
            {"det:a": 1, "count:log": 0.0}, {"det:b": 1, "count:log": 1.0},
            {"det:c": 1, "count:log": 2.0}, {"det:b": 1, "count:log": 3.0},
            {"det:e": 1, "count:log": 1.0},
        ],
        sig_train=np.array([0] * 10 + [1] * 5 + [2] * 2),
        y_train=np.array([1] * 8 + [0] * 2 + [0] * 5 + [0, 1]),
        sig_validation=np.array([0, 0, 0, 1, 1, 2, 2, 2, 3]),
        y_validation=np.array([1, 0, 0, 1, 1, 0, 0, 0, 1]),
        released=np.array([0.1, 0.6, 0.4, 0.9, 0.2]),
        lanl_tuned=np.array([0.8, 0.3, 0.5, 0.1, 0.6]),
    )


def test_training_only_preprocessing_and_no_refit_on_validation(tmp_path: Path):
    original = fixture()
    # One validation signature with both labels gives tied AP for every choice of C.
    # Altering its features must not change fitted preprocessing or train predictions.
    original.update(sig_validation=np.array([3, 3]), y_validation=np.array([1, 0]))
    changed = {**original, "embedding": original["embedding"].copy(),
               "numeric_records": list(original["numeric_records"])}
    changed["embedding"][3:] = [[1024, -1099], [-899, 1055]]
    changed["numeric_records"][3:] = [{"never-trained": 1, "count:log": 75.0}] * 2
    first, meta1 = fit(tmp_path / "orig", **original)
    second, meta2 = fit(tmp_path / "altered", **changed)
    for arm in ("kev_guide_readout", "exact_logistic", "kev_plus_exact"):
        np.testing.assert_allclose(first[arm][:3], second[arm][:3], atol=1e-12, rtol=0)
        assert meta1["arms"][arm]["selected_c"] == meta2["arms"][arm]["selected_c"] == 0.01
    bundle = joblib.load(tmp_path / "altered" / meta2["model_file"])
    assert set(bundle["vectorizer"].get_feature_names_out()) == {
        "count:log", "det:a", "det:b", "det:c"
    }
    assert bundle["projection"].shape == (2, 128)
    counts = np.bincount(changed["sig_train"], minlength=5)
    expected_mean = np.average(changed["embedding"][:3], axis=0, weights=counts[:3])
    np.testing.assert_allclose(bundle["scaler"].mean_, expected_mean @ bundle["projection"])


def test_label_count_weighting_and_incident_level_ap_match_expanded_rows(tmp_path: Path):
    data = fixture()
    scores, receipt = fit(tmp_path, **data)
    train = data["sig_train"]
    val = data["sig_validation"]
    vec = DictVectorizer()
    train_x = vec.fit_transform([data["numeric_records"][i] for i in train])
    all_x = vec.transform(data["numeric_records"])
    candidates = []
    for c in [0.01, 0.1, 1.0, 10.0]:
        model = LogisticRegression(C=c, solver="lbfgs", tol=1e-10, max_iter=2000)
        model.fit(train_x, data["y_train"])
        all_score = model.predict_proba(all_x)[:, 1]
        ap = average_precision_score(data["y_validation"], all_score[val])
        candidates.append((ap, c, all_score))
    best_ap, best_c, best_scores = max(candidates, key=lambda case: case[0])
    assert receipt["arms"]["exact_logistic"]["selected_c"] == best_c
    assert receipt["arms"]["exact_logistic"]["validation_ap"] == pytest.approx(best_ap)
    np.testing.assert_allclose(scores["exact_logistic"], best_scores, rtol=1e-5)
    assert receipt["arms"]["kev_released"]["validation_ap"] == pytest.approx(
        average_precision_score(data["y_validation"], data["released"][val])
    )
    np.testing.assert_array_equal(scores["kev_released"], data["released"])
    np.testing.assert_array_equal(scores["kev_lanl_head"], data["lanl_tuned"])
    expected_primary = max(
        ("kev_released", "kev_lanl_head", "kev_guide_readout", "kev_plus_exact"),
        key=lambda arm: average_precision_score(data["y_validation"], scores[arm][val]),
    )
    assert receipt["primary_arm"] == expected_primary


def test_flat_validation_ties_prefer_smaller_c_and_released_head(tmp_path: Path):
    data = fixture()
    data.update(sig_validation=np.array([1, 1, 1]), y_validation=np.array([0, 0, 1]))
    scores, receipt = fit(tmp_path, **data)
    assert set(scores) == {
        "kev_released", "kev_lanl_head", "kev_guide_readout", "exact_logistic", "kev_plus_exact"
    }
    assert receipt["primary_arm"] == "kev_released"
    for arm in ("kev_guide_readout", "exact_logistic", "kev_plus_exact"):
        assert receipt["arms"][arm]["selected_c"] == 0.01
        assert receipt["arms"][arm]["validation_ap"] == pytest.approx(1 / 3)


def test_exact_control_converges_for_sparse_high_frequency_signatures():
    """A sparse rare-detector problem with very different per-signature weights."""
    from scipy import sparse
    from research.guide_kev_v1.readout import _fit_arm
    rng = np.random.default_rng(17)
    n = 240
    indicators = sparse.eye(n, format="csr")
    # Varying counts and a common category plus rare detector columns create many
    # poorly conditioned directions without manufacturing per-observation labels.
    x = sparse.hstack((indicators, np.ones((n, 1)), np.log1p(rng.integers(1, 50, size=(n, 4)))), format="csr")
    rows = np.repeat(np.arange(n), 2)
    labels = np.tile([0, 1], n)
    frequencies = np.maximum(1, (300000 / np.arange(1, n + 1) ** 1.8).astype(int))
    positives = rng.binomial(frequencies, rng.beta(.4, .7, n))
    weights = np.column_stack((frequencies - positives, positives)).ravel()
    val = np.arange(n)
    winner, scores, details = _fit_arm(x, rows, labels, weights, val, val, (np.arange(n) % 2))
    assert [c["c"] for c in details["candidates"]] == [.01, .1, 1.0, 10.0]
    assert all(c["iterations"] < winner.max_iter for c in details["candidates"])
    assert np.isfinite(scores).all()
