"""Model arms for the GUIDE first-alert organization-holdout experiment.

History vectors are frozen, causal neighbor aggregates computed by the caller.
This module takes explicitly partitioned training and validation labels only.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import sklearn
import torch
import xgboost
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from torch import nn
from xgboost import XGBClassifier

_RELATIONS = ("device", "account")
_XGB = {
    "n_estimators": 150,
    "max_depth": 5,
    "learning_rate": 0.07,
    "tree_method": "hist",
    "device": "cpu",
    "n_jobs": 4,
    "subsample": 1.0,
    "colsample_bytree": 1.0,
    "objective": "binary:logistic",
    "eval_metric": "logloss",
}
_NN = {
    "hidden": 64,
    "batch_size": 512,
    "learning_rate": 0.001,
    "weight_decay": 0.01,
    "epochs": 12,
    "patience": 3,
    "dropout": 0.1,
    "optimizer": "AdamW",
    "loss": "unweighted binary cross entropy with logits",
    "selection": "maximum validation average precision; first epoch on ties",
}


def _split_validation(x, h, mask, train_idx, val_idx, test_idx, y_train, y_val):
    if x.ndim != 2 or x.shape[1] < 1 or h.shape != (len(x), len(_RELATIONS), x.shape[1]):
        raise ValueError("Expected x [N,F] and h [N,2,F] with at least one feature")
    if mask.shape != h.shape[:2] or mask.dtype != np.bool_:
        raise ValueError("Expected boolean history mask [N,2]")
    if x.dtype != np.float32 or h.dtype != np.float32:
        raise ValueError("Expected float32 current and history features")
    visited = np.zeros(len(x), dtype=bool)
    receipt = {}
    for name, idx in (("train", train_idx), ("validation", val_idx), ("test", test_idx)):
        if idx.ndim != 1 or idx.size == 0 or idx.dtype.kind not in "iu":
            raise ValueError(f"{name} indices must be a nonempty integer vector")
        if int(idx.min()) < 0 or int(idx.max()) >= len(x):
            raise ValueError(f"{name} indices out of bounds")
        if len(np.unique(idx)) != len(idx) or visited[idx].any():
            raise ValueError("Fit/prediction splits must be internally unique and disjoint")
        visited[idx] = True
        receipt[name] = {
            "count": len(idx),
            "min_row_index": int(idx.min()),
            "max_row_index": int(idx.max()),
        }
    for name, y, idx in (("train", y_train, train_idx), ("validation", y_val, val_idx)):
        if y.shape != idx.shape or not np.array_equal(np.unique(y), [0, 1]):
            raise ValueError(f"{name} requires aligned binary labels including both classes")
    return receipt


def _flat_with_history(x, h, mask, idx):
    observed = mask[idx]
    available = np.where(observed[..., None], h[idx], np.float32(0))
    return np.concatenate(
        (x[idx], available.reshape(len(idx), -1), observed.astype(np.float32)), axis=1
    )


def _array_digest(arrays):
    """Hash fitted numeric contents independent of the serialization container."""
    digest = hashlib.sha256()
    for name, array in arrays:
        array = np.ascontiguousarray(array)
        digest.update(f"{name}|{array.dtype.str}|{array.shape}\0".encode())
        digest.update(memoryview(array).cast("B"))
    return digest.hexdigest()


def _fit_trees(x, h, mask, train_idx, test_idx, y_train, seed, out_dir, use_history):
    arm = "history_xgb" if use_history else "static_xgb"
    config = {**_XGB, "random_state": seed}
    model = XGBClassifier(**config)
    train = _flat_with_history(x, h, mask, train_idx) if use_history else x[train_idx]
    model.fit(train, y_train)
    del train
    model_file = f"{arm}.ubj"
    model.save_model(out_dir / model_file)
    test = _flat_with_history(x, h, mask, test_idx) if use_history else x[test_idx]
    return model.predict_proba(test)[:, 1], {
        "model_file": model_file,
        "fit_sha256": hashlib.sha256((out_dir / model_file).read_bytes()).hexdigest(),
        "config": config,
        "feature_normalization": "none",
        "inputs": "current, masked per-relation means, and mask bits" if use_history
        else "current only",
        "fit_split": "train only; fixed rounds",
    }


def _fit_logistic(x, train_idx, test_idx, y_train, seed, out_dir):
    config = {"random_state": seed, "max_iter": 1000, "solver": "lbfgs"}
    model = make_pipeline(StandardScaler(), LogisticRegression(**config))
    model.fit(x[train_idx], y_train)
    scaler, classifier = model.steps[0][1], model.steps[1][1]
    model_file = "logistic.joblib"
    joblib.dump(model, out_dir / model_file)
    fitted = (
        ("mean", scaler.mean_),
        ("scale", scaler.scale_),
        ("weights", classifier.coef_),
        ("intercept", classifier.intercept_),
        ("classes", classifier.classes_),
    )
    return model.predict_proba(x[test_idx])[:, 1], {
        "model_file": model_file,
        "fit_sha256": _array_digest(fitted),
        "config": config,
        "feature_normalization": "StandardScaler fit on training current features",
        "inputs": "current only",
        "fit_split": "train only",
    }


class _LateFusion(nn.Module):
    """One-hop relation-specific message projections and a shared alert readout."""

    def __init__(self, features: int):
        super().__init__()
        hidden = _NN["hidden"]
        self.current = nn.Linear(features, hidden)
        self.messages = nn.ModuleList(nn.Linear(features, hidden) for _ in _RELATIONS)
        self.readout = nn.Sequential(
            nn.Linear(hidden * (1 + len(_RELATIONS)) + len(_RELATIONS), hidden),
            nn.ReLU(),
            nn.Dropout(_NN["dropout"]),
            nn.Linear(hidden, 1),
        )

    def forward(self, x, h, mask):
        current = self.current(x).relu()
        messages = [
            layer(h[:, i, :]).relu() * mask[:, i, None]
            for i, layer in enumerate(self.messages)
        ]
        return self.readout(torch.cat((current, *messages, mask), dim=1)).squeeze(1)


def _fit_neural_normalizer(x, h, mask, idx):
    """Fit means/scales on train only; absent histories are not observations."""
    current = StandardScaler().fit(x[idx])
    mean_h = np.zeros(h.shape[1:], dtype=np.float32)
    scale_h = np.ones_like(mean_h)
    for channel in range(len(_RELATIONS)):
        channel_idx = idx[mask[idx, channel]]
        if channel_idx.size:
            history = StandardScaler().fit(h[channel_idx, channel, :])
            mean_h[channel] = history.mean_
            scale_h[channel] = history.scale_
    return {
        "current_mean": current.mean_.astype(np.float32),
        "current_scale": current.scale_.astype(np.float32),
        "history_mean": mean_h,
        "history_scale": scale_h,
    }


def _neural_features(x, h, mask, idx, normalizer, device):
    """Keep split-specific tensors on CPU unless enough CUDA memory is free."""
    current = (x[idx] - normalizer["current_mean"]) / normalizer["current_scale"]
    observed = mask[idx]
    history = np.zeros((len(idx), *h.shape[1:]), dtype=np.float32)
    for channel in range(len(_RELATIONS)):
        present = observed[:, channel]
        history[present, channel, :] = (
            h[idx[present], channel, :] - normalizer["history_mean"][channel]
        ) / normalizer["history_scale"][channel]
    features = tuple(torch.from_numpy(a) for a in (current, history, observed.astype(np.float32)))
    if device.type == "cuda":
        needed = sum(t.numel() * t.element_size() for t in features)
        free, _ = torch.cuda.mem_get_info(device)
        if needed < min(free // 3, max(free - 512 * 1024**2, 0)):
            return tuple(t.to(device) for t in features)
    return features


def _batch(features, idx, device, use_history):
    current = features[0][idx].to(device)
    if use_history:
        return (current, features[1][idx].to(device), features[2][idx].to(device))
    # Only the history values and mask bits are clamped. Architecture, capacity
    # (parameter count), training loop, optimizer, and seed remain identical.
    return (
        current,
        current.new_zeros((current.shape[0], len(_RELATIONS), current.shape[1])),
        current.new_zeros((current.shape[0], len(_RELATIONS))),
    )


def _neural_scores(model, features, device, use_history):
    model.eval()
    with torch.inference_mode():
        logits = [
            model(*_batch(features, slice(start, start + _NN["batch_size"]), device, use_history))
            for start in range(0, len(features[0]), _NN["batch_size"])
        ]
        return torch.cat(logits).sigmoid().cpu().numpy()


def _fit_neural(train, validation, y_train, y_val, seed, device, use_history):
    """Train the same model twice, with/without observed history inputs."""
    with torch.random.fork_rng(devices=[] if device.type == "cpu" else [device.index]):
        torch.manual_seed(seed)
        rn_device = train[0].device
        # Permutations do not depend on whether the split fit in CUDA memory.
        generator = torch.Generator(device="cpu").manual_seed(seed)
        model = _LateFusion(train[0].shape[1]).to(device)
        target = torch.as_tensor(y_train, dtype=torch.float32, device=rn_device)
        optimizer = torch.optim.AdamW(
            model.parameters(), lr=_NN["learning_rate"], weight_decay=_NN["weight_decay"],
        )
        loss_fn = nn.BCEWithLogitsLoss()
        best_ap = -1.0
        best_epoch = 0
        ap_by_epoch = []
        best_state = None
        for epoch in range(1, _NN["epochs"] + 1):
            model.train()
            order = torch.randperm(len(target), generator=generator, device="cpu").to(rn_device)
            for batch in order.split(_NN["batch_size"]):
                optimizer.zero_grad(set_to_none=True)
                logits = model(*_batch(train, batch, device, use_history))
                loss = loss_fn(logits, target[batch].to(device))
                loss.backward()
                optimizer.step()
            scores = _neural_scores(model, validation, device, use_history)
            ap = float(average_precision_score(y_val, scores))
            ap_by_epoch.append(ap)
            if ap > best_ap:
                best_ap, best_epoch = ap, epoch
                best_state = {
                    name: tensor.detach().cpu().clone()
                    for name, tensor in model.state_dict().items()
                }
            if epoch - best_epoch >= _NN["patience"]:
                break
        assert best_state is not None
        model.load_state_dict(best_state)
        return model, best_state, {
            "parameters": sum(p.numel() for p in model.parameters()),
            "epochs_run": len(ap_by_epoch),
            "best_epoch": best_epoch,
            "best_validation_average_precision": best_ap,
            "validation_average_precision_by_epoch": ap_by_epoch,
        }


def fit_predict(
    x: np.ndarray,
    h: np.ndarray,
    mask: np.ndarray,
    train_idx: np.ndarray,
    val_idx: np.ndarray,
    test_idx: np.ndarray,
    y_train: np.ndarray,
    y_val: np.ndarray,
    *,
    seed: int = 42,
    out_dir: Path,
) -> tuple[dict[str, np.ndarray], dict[str, Any]]:
    """Return test probabilities in test_idx order and a serializable fit receipt."""
    splits = _split_validation(x, h, mask, train_idx, val_idx, test_idx, y_train, y_val)
    out_dir.mkdir(parents=True, exist_ok=True)
    probabilities, arms = {}, {}
    probabilities["logistic"], arms["logistic"] = _fit_logistic(
        x, train_idx, test_idx, y_train, seed, out_dir
    )
    for arm, use_history in (("static_xgb", False), ("history_xgb", True)):
        probabilities[arm], arms[arm] = _fit_trees(
            x, h, mask, train_idx, test_idx, y_train, seed, out_dir, use_history
        )

    os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")
    device = torch.device(f"cuda:{torch.cuda.current_device()}"
                          if torch.cuda.is_available() else "cpu")
    previous_deterministic = torch.are_deterministic_algorithms_enabled()
    previous_warn_only = torch.is_deterministic_algorithms_warn_only_enabled()
    previous_threads = torch.get_num_threads()
    try:
        torch.use_deterministic_algorithms(True)
        if device.type == "cpu":
            torch.set_num_threads(min(4, previous_threads))
        normalizer = _fit_neural_normalizer(x, h, mask, train_idx)
        train = _neural_features(x, h, mask, train_idx, normalizer, device)
        validation = _neural_features(x, h, mask, val_idx, normalizer, device)
        fitted = {}
        for arm, use_history in (("static_mlp", False), ("temporal_gnn", True)):
            model, state, selection = _fit_neural(
                train, validation, y_train, y_val, seed, device, use_history
            )
            fitted[arm] = model, use_history
            model_file = f"{arm}.pt"
            fitted_normalizer = {
                k: v for k, v in normalizer.items() if use_history or k.startswith("current_")
            }
            torch.save({
                "state_dict": state,
                "normalizer": {k: torch.from_numpy(v) for k, v in fitted_normalizer.items()},
                "use_history": use_history,
                "features": x.shape[1],
                "relations": _RELATIONS,
                "hidden": _NN["hidden"],
                "dropout": _NN["dropout"],
            }, out_dir / model_file)
            parameters = [(k, v.numpy()) for k, v in state.items()]
            arms[arm] = {
                **selection,
                "config": dict(_NN),
                "model_file": model_file,
                "fit_sha256": _array_digest([*parameters, *fitted_normalizer.items()]),
                "feature_normalization": (
                    "training current and observed history by relation"
                    if use_history else "training current; history/mask clamped to zero"
                ),
                "inputs": (
                    "current, masked per-relation means, and mask bits"
                    if use_history else "current only (identical network; history/mask zeroed)"
                ),
                "fit_split": "train only; validation only for checkpoint selection",
            }
        del train, validation
        test = _neural_features(x, h, mask, test_idx, normalizer, device)
        for arm, (model, use_history) in fitted.items():
            probabilities[arm] = _neural_scores(model, test, device, use_history)
    finally:
        if device.type == "cpu":
            torch.set_num_threads(previous_threads)
        torch.use_deterministic_algorithms(previous_deterministic, warn_only=previous_warn_only)

    return probabilities, {
        "seed": int(seed),
        "features": int(x.shape[1]),
        "history_relations": list(_RELATIONS),
        "splits": splits,
        "neural_device": str(device),
        "gpu_name": torch.cuda.get_device_name(device) if device.type == "cuda" else None,
        "neural_deterministic_algorithms": True,
        "cuda_version": torch.version.cuda,
        "cublas_workspace_config": os.environ["CUBLAS_WORKSPACE_CONFIG"],
        "versions": {
            "numpy": np.__version__,
            "scikit-learn": sklearn.__version__,
            "torch": str(torch.__version__),
            "xgboost": xgboost.__version__,
        },
        "arms": arms,
    }
