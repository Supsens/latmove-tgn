"""GUIDE first-alert readouts, with no test labels accepted by the fitting API.

Fixed before evaluation: project frozen Kev decision vectors with a seed-42
Gaussian matrix into 128 dimensions. Standardize the projected columns with
training-incident weights, then divide by sqrt(128) to give the embedding block
unit expected squared norm on training incidents (apart from constant columns).
Exact prefixed indicator and log-count features keep their supplied scales.
"""

from __future__ import annotations

import hashlib
import platform
import warnings
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import scipy
import sklearn
from scipy import sparse
from sklearn.exceptions import ConvergenceWarning
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

_DIM = 128
_SEED = 42
_GRID = (0.01, 0.1, 1.0, 10.0)
_OPTIMIZER = {"solver": "newton-cg", "tol": 1e-8, "max_iter": 300}
_PRIMARY_ORDER = ("kev_released", "kev_lanl_head", "kev_guide_readout", "kev_plus_exact")
_LEARNED = ("kev_guide_readout", "exact_logistic", "kev_plus_exact")


def _incidents(signatures, labels, n_signatures, name):
    ids, y = np.asarray(signatures), np.asarray(labels)
    if (ids.ndim != 1 or not ids.size or ids.dtype.kind not in "iu"
            or ids.min() < 0 or ids.max() >= n_signatures):
        raise ValueError(f"{name}: expected nonempty integer indices into the signature table")
    if ids.shape != y.shape or not np.array_equal(np.unique(y), [0, 1]):
        raise ValueError(f"{name}: expected aligned incident labels including both binary classes")
    return ids.astype(np.intp, copy=False), y.astype(np.int8, copy=False)


def _fit_arm(x, train_rows, labels, weights, val_ids, val_inverse, y_val):
    # At most two distinct label outcomes for any one signature. Retain both
    # rows, including a zero-weight row when that class was never observed.
    train_x, val_x = x[train_rows], x[val_ids]
    trials = []
    best_ap = -1.0
    for c in _GRID:
        # Many rare indicators and large signature-count differences make the
        # sparse L2 problem ill-conditioned. Newton-CG uses Hessian-vector
        # products, not a dense Hessian; the objective and intercept are unchanged.
        model = LogisticRegression(C=c, **_OPTIMIZER)
        with warnings.catch_warnings():
            warnings.simplefilter("error", ConvergenceWarning)
            model.fit(train_x, labels, sample_weight=weights)
        val_scores = model.predict_proba(val_x)[:, 1][val_inverse]
        ap = float(average_precision_score(y_val, val_scores))
        trials.append({"c": c, "validation_ap": ap, "iterations": int(model.n_iter_[0])})
        if ap > best_ap:  # Ascending C; an exact tie retains the earlier (smaller) C.
            winner, best_ap = model, ap
    return winner, winner.predict_proba(x)[:, 1], {
        "selected_c": float(winner.C), "validation_ap": best_ap, "candidates": trials,
    }


def fit_readouts(
    embedding: np.ndarray,
    numeric_records: list[dict],
    sig_train: np.ndarray,
    y_train: np.ndarray,
    sig_validation: np.ndarray,
    y_validation: np.ndarray,
    released: np.ndarray,
    lanl_tuned: np.ndarray,
    out_dir: Path,
) -> tuple[dict[str, np.ndarray], dict[str, Any]]:
    """Score all signatures; tune each regularized readout on validation incidents only."""
    emb = np.asarray(embedding)
    if emb.ndim != 2 or min(emb.shape) < 1 or emb.dtype != np.float32:
        raise ValueError("Expected a nonempty [signatures, hidden] float32 decision embedding")
    size, hidden = emb.shape
    if len(numeric_records) != size:
        raise ValueError("Exact feature records must align with the signature table")
    train, y_tr = _incidents(sig_train, y_train, size, "train")
    val, y_val = _incidents(sig_validation, y_validation, size, "validation")
    scores = {"kev_released": np.asarray(released), "kev_lanl_head": np.asarray(lanl_tuned)}
    for name, score in scores.items():
        if score.shape != (size,) or not np.all(np.isfinite(score)):
            raise ValueError(f"{name}: expected one finite score per signature")
    arms = {
        name: {"validation_ap": float(average_precision_score(y_val, score[val]))}
        for name, score in scores.items()
    }
    train_ids, inverse = np.unique(train, return_inverse=True)
    frequencies = np.bincount(inverse)
    counts = np.bincount(2 * inverse + y_tr, minlength=2 * len(train_ids))
    train_rows = np.repeat(train_ids, 2)
    train_labels = np.tile([0, 1], len(train_ids))
    val_ids, val_inverse = np.unique(val, return_inverse=True)
    projection = np.random.Generator(np.random.PCG64(_SEED)).standard_normal((hidden, _DIM))
    projection /= np.sqrt(_DIM)
    projected = np.empty((size, _DIM), dtype=np.float64)
    vectorizer = DictVectorizer(dtype=np.float64, sparse=True, sort=True)
    vectorizer.fit(numeric_records[i] for i in train_ids)
    exact = vectorizer.transform(numeric_records)
    fitted: dict[str, LogisticRegression] = {}
    with threadpool_limits(limits=2):
        # Do not materialize an additional float64 copy of the entire Kev cache.
        for start in range(0, size, 1024):
            block = slice(start, start + 1024)
            projected[block] = emb[block] @ projection
        scaler = StandardScaler().fit(projected[train_ids], sample_weight=frequencies)
        scaler.transform(projected, copy=False)
        projected /= np.sqrt(_DIM)
        for arm in _LEARNED:
            if arm == "exact_logistic":
                x = exact
            elif arm == "kev_guide_readout":
                x = projected
            else:
                x = sparse.hstack((projected, exact), format="csr")
            fitted[arm], scores[arm], arms[arm] = _fit_arm(
                x, train_rows, train_labels, counts, val_ids, val_inverse, y_val
            )
    primary = max(_PRIMARY_ORDER, key=lambda arm: arms[arm]["validation_ap"])
    versions = {
        "python": platform.python_version(), "numpy": np.__version__, "scipy": scipy.__version__,
        "scikit_learn": sklearn.__version__, "joblib": joblib.__version__,
    }
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "guide_readouts.joblib"
    joblib.dump({
        "projection": projection, "scaler": scaler, "embedding_divisor": float(np.sqrt(_DIM)),
        "vectorizer": vectorizer, "models": fitted, "versions": versions,
        "combined_column_order": ["kev_guide_readout", "exact_logistic"],
    }, path)
    with path.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    return scores, {
        "primary_arm": primary, "primary_tie_order": list(_PRIMARY_ORDER), "arms": arms,
        "selection": "maximum unweighted incident-level validation AP; no validation refit",
        "training": {
            "incidents": len(train), "signatures": len(train_ids),
            "positive_incidents": int(y_tr.sum()), "weighted_rows": len(train_rows),
            "sample_weight": "observed train signature/class counts; no class rebalancing",
            **_OPTIMIZER, "penalty": "L2",
        },
        "validation": {"incidents": len(val), "signatures": len(val_ids),
                       "positive_incidents": int(y_val.sum())},
        "c_grid_ascending_tie_preference": list(_GRID),
        "projection": {"rng": "numpy PCG64", "seed": _SEED, "input_dim": hidden,
                       "output_dim": _DIM, "matrix": "iid Gaussian / sqrt(128)",
                       "scaling": "train incident mean/std, then divide by sqrt(128)"},
        "exact_features": {"vocabulary_fit": "train signatures only; unseen key ignored",
                           "n_features": len(vectorizer.vocabulary_), "scaling": "as supplied"},
        "model_file": path.name, "model_sha256": digest, "versions": versions,
    }
