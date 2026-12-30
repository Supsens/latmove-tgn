"""Hold architecture and optimizer fixed while changing the stream that writes memory."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import torch
import xgboost as xgb
from census import HERE, JOINT, ROOT, V3, require, sha
from history import WIDTH, K

sys.path.insert(0, str(ROOT))
from research.atlas_joint import train
from results_final_delivery.supervised_temporal_shadow import network as net

SEEDS = (42, 43, 44)
NAMES = (
    *tuple(
        f"{arm}-{inputs}-{seed}"
        for arm in ("thin", "intact")
        for inputs in ("auth", "joint")
        for seed in SEEDS
    ),
    "tree",
    "source",
    "current",
)
# Extra bits encode diagnostic controls, never input to a learned detector.
SAMPLE, TAG, REMOTE, SOURCE, CURRENT, AMBIGUOUS = 1, 2, 4, 8, 16, 32


def pooled(current, messages):
    # All unused message slots are zero. Fixed divisors preserve occupancy.
    pooled = messages.mean(axis=2, dtype=np.float32)
    parts = [current[:, :-4]]
    for side in (0, 1):
        parts.extend([pooled[:, side, :-6], pooled[:, side, -2:]])
    return np.ascontiguousarray(np.column_stack(parts), dtype=np.float32)


class Prepared:
    def __init__(self, n):
        self.current = np.empty((n, WIDTH), np.float32)
        self.msg = np.empty((n, 2, K, WIDTH + 2), np.float32)
        self.mask = np.empty((n, 2, K), bool)
        self.cursor = 0

    def add(self, batch):
        n = len(batch[0])
        (
            self.current[self.cursor : self.cursor + n],
            self.msg[self.cursor : self.cursor + n],
            self.mask[self.cursor : self.cursor + n],
        ) = batch
        self.cursor += n

    def gather(self, ids):
        require(self.cursor == len(self.current), "Incomplete fit inputs")
        return self.current[ids], self.msg[ids], self.mask[ids]

    def train(self, y, out):
        require(
            self.cursor == len(self.current) == len(y) == 100598 and y.sum() == 598, "Training size"
        )
        require(not np.any(self.msg[~self.mask]), "Unmasked absent edge")
        attributes = self.current[:, -4:].copy()
        earlier = self.msg[:, :, :, -6:-2].copy()
        models = {}
        for inputs in ("auth", "joint"):
            self.current[:, -4:] = attributes if inputs == "joint" else 0
            self.msg[:, :, :, -6:-2] = earlier if inputs == "joint" else 0
            for seed in SEEDS:
                key = f"intact-{inputs}-{seed}"
                model, loss = train.fit(self, y, seed)
                path = out / (key + ".npz")
                np.savez(path, **{k: v.detach().numpy() for k, v in model.state_dict().items()})
                models[key] = dict(sha=sha(path), loss=loss)
                print(key, "training loss", round(loss[-1], 6), flush=True)
        features = pooled(self.current, self.msg)
        tree = xgb.XGBClassifier(
            n_estimators=200,
            learning_rate=0.1,
            max_depth=4,
            tree_method="hist",
            objective="binary:logistic",
            random_state=42,
            n_jobs=2,
            scale_pos_weight=float(np.sqrt((len(y) - y.sum()) / y.sum())),
        )
        tree.fit(features, y)
        path = out / "tree.json"
        tree.get_booster().save_model(path)
        models["tree"] = dict(
            sha=sha(path), width=features.shape[1], estimators=200, max_depth=4, learning_rate=0.1
        )
        return models


def restored(path, digest):
    require(sha(path) == digest, "Weight hash: " + str(path))
    model = net.TemporalNet(WIDTH)
    with np.load(path, allow_pickle=False) as state:
        model.load_state_dict({k: torch.from_numpy(state[k]) for k in state.files}, strict=True)
    return model.eval()


class Panel:
    def __init__(self, out, metadata, pilot=False):
        self.models = {}
        for key in NAMES[:-3]:
            arm, inputs, seed = key.split("-")
            if arm == "thin" or pilot:
                base = inputs + "-" + seed
                self.models[key] = restored(JOINT / (base + ".npz"), V3["models"][base]["sha256"])
            else:
                self.models[key] = restored(out / (key + ".npz"), metadata[key]["sha"])
        self.tree = None
        if not pilot:
            require(sha(out / "tree.json") == metadata["tree"]["sha"], "Tree hash")
            self.tree = xgb.Booster(params={"nthread": 2})
            self.tree.load_model(out / "tree.json")
            self.tree.set_param({"nthread": 2})

    @torch.inference_mode()
    def predict(self, enc, flags, chunk=4096):
        numbers = np.arange(len(flags))
        y = np.empty((len(flags), len(NAMES)), np.float32)
        for offset in range(0, len(numbers), chunk):
            ids = numbers[offset : offset + chunk]
            scores = y[offset : offset + len(ids)]
            current, message, valid = enc.gather(ids)
            if self.tree is not None:
                scores[:, -3] = self.tree.inplace_predict(pooled(current, message))
            else:
                scores[:, -3] = 0
            x, v, m = map(torch.from_numpy, (current, message, valid))
            # No writes to enc.current or to the memory used for the next batch.
            for inputs in ("joint", "auth"):
                if inputs == "auth":
                    x[:, -4:] = 0
                    v[:, :, :, -6:-2] = 0
                for j, (key, model) in enumerate(self.models.items()):
                    if "-" + inputs + "-" in key:
                        scores[:, j] = torch.sigmoid(model(x, v, m)).numpy()
        y[:, -2] = (flags & SOURCE) != 0
        y[:, -1] = (flags & CURRENT) != 0
        require(np.isfinite(y).all() and y.min() >= 0 and y.max() <= 1, "Invalid prediction")
        return y


def configure():
    require(net.K == K and net.HIDDEN == 32 and list(SEEDS) == train.SEEDS, "Model settings")
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    require(
        sha(JOINT / "receipt.json")
        == "6ca8fc9747879c310fe77b095b654a13db372b3950776b5819738329068c5b29",
        "Changed paired study receipt",
    )
    return {
        p.name: sha(p) for p in [Path(net.__file__), Path(train.__file__), HERE / "PROTOCOL.md"]
    }
