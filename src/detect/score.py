"""Thresholding and risk helpers."""

from __future__ import annotations

import numpy as np


def choose_threshold(y_true: np.ndarray, scores: np.ndarray, max_fpr: float = 0.05) -> float:
    """Pick the score cutoff with best F1 on the provided labels (validation)."""
    if len(scores) == 0:
        return 0.5
    qs = np.unique(np.quantile(scores, np.linspace(0.5, 0.999, 80)))
    best_t, best_f1 = float(np.median(scores)), -1.0
    for t in qs:
        pred = scores >= t
        tp = int(((y_true == 1) & pred).sum())
        fp = int(((y_true == 0) & pred).sum())
        fn = int(((y_true == 1) & ~pred).sum())
        prec = tp / max(tp + fp, 1)
        rec = tp / max(tp + fn, 1)
        f1 = 2 * prec * rec / max(prec + rec, 1e-12)
        fpr = fp / max(int((y_true == 0).sum()), 1)
        if fpr > max_fpr:
            continue
        if f1 > best_f1:
            best_f1, best_t = f1, float(t)
    if best_f1 < 0:
        return float(np.quantile(scores, 0.95))
    return best_t


def binary_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    tp = int(((y_true == 1) & (y_pred == 1)).sum())
    fp = int(((y_true == 0) & (y_pred == 1)).sum())
    tn = int(((y_true == 0) & (y_pred == 0)).sum())
    fn = int(((y_true == 1) & (y_pred == 0)).sum())
    prec = tp / max(tp + fp, 1)
    rec = tp / max(tp + fn, 1)
    f1 = 2 * prec * rec / max(prec + rec, 1e-12)
    fpr = fp / max(fp + tn, 1)
    return {
        "precision": prec,
        "recall": rec,
        "f1": f1,
        "fpr": fpr,
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
    }
