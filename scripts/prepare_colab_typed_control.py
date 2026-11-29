"""Embed only sanitized feature vectors in a portable Colab control notebook."""

import argparse
import base64
import gzip
import hashlib
import json
from pathlib import Path


def load_rows(source: Path, name: str) -> dict:
    rows = [json.loads(line) for line in source.read_text(encoding="utf-8").splitlines() if line]
    if not rows:
        raise ValueError(f"missing rows in {name}")
    features = list(rows[0]["state"])
    designs = [
        [float(row["state"][feature]) for feature in features]
        for row in rows
    ]
    return {"feature_names": features, "features": designs, "labels": [
        int(row["questions"]["published_annotation"]["label"]) for row in rows
    ]}


def package(source: Path, output: Path) -> None:
    rows = {
        name: load_rows(source / f"{name}.jsonl", name)
        for name in ("train", "validation")
    }
    if rows["train"]["feature_names"] != rows["validation"]["feature_names"]:
        raise ValueError("feature order mismatch")
    payload = json.dumps(rows, separators=(",", ":"), allow_nan=False).encode()
    digest = hashlib.sha256(payload).hexdigest()
    blob = base64.b64encode(gzip.compress(payload, mtime=0)).decode()
    code = [
        "import base64, gzip, hashlib, json, platform\n",
        "import numpy as np\n",
        "import sklearn\n",
        "from sklearn.linear_model import LogisticRegression\n",
        "from sklearn.metrics import average_precision_score\n",
        "from sklearn.pipeline import make_pipeline\n",
        "from sklearn.preprocessing import StandardScaler\n\n",
        f"payload = gzip.decompress(base64.b64decode({blob!r}))\n",
        f"assert hashlib.sha256(payload).hexdigest() == {digest!r}\n",
        "rows = json.loads(payload)\n",
        "train, validation = rows['train'], rows['validation']\n",
        "control = make_pipeline(StandardScaler(),\n",
        "    LogisticRegression(max_iter=1000, random_state=42))\n",
        "control.fit(np.array(train['features']), np.array(train['labels']))\n",
        "scores = control.predict_proba(np.array(validation['features']))[:, 1]\n",
        "print(json.dumps({'scope': 'published-annotation membership proxy',\n",
        "    'train': len(train['labels']), 'validation': len(validation['labels']),\n",
        "    'ap': float(average_precision_score(validation['labels'], scores)),\n",
        "    'scikit_learn': sklearn.__version__, 'python': platform.python_version(),\n",
        "    'sha256': hashlib.sha256(payload).hexdigest()}, indent=2))\n",
    ]
    notebook = {
        "cells": [
            {"cell_type": "markdown", "metadata": {}, "source": [
                "# Reproduce the typed-triage logistic control\n",
                "Balanced retrospective LANL case-control slice. The input contains numeric "
                "features and published-annotation membership labels only. This measures "
                "the label proxy rather than real-world compromise probability."
            ]},
            {"cell_type": "code", "metadata": {}, "source": code,
             "execution_count": None, "outputs": []},
        ],
        "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python",
                                    "name": "python3"}},
        "nbformat": 4,
        "nbformat_minor": 0,
    }
    with output.open("x", encoding="utf-8") as stream:
        json.dump(notebook, stream, indent=1)
    print(f"numeric payload SHA-256: {digest}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    package(args.source, args.output)
