"""Forecast authentication marks using only pre-campaign training interactions."""

from __future__ import annotations

import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np
import torch
from torch import nn

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "atlas_continuous"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "atlas_horizon"))
from history import Carry, K
from horizon import Stream

del sys.path[:2]

HERE = Path(__file__).resolve().parent
DESIGN = "f8f5bf9019b3d6f21dbb25cb0f36b9b90e8c805b35110e2c2a726357edde56e8"
FIT, CAL, END30 = 115200, 147600, 2592000
SEEDS = (42, 43, 44)
LIMIT = 262144
NAMES = ("marginal", "recent", "static", *(f"graph-{s}" for s in SEEDS))


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def save(path, x):
    tmp = path.with_suffix(".writing")
    tmp.write_bytes((json.dumps(x, sort_keys=True, indent=2, allow_nan=False) + "\n").encode())
    tmp.replace(path)


def configure():
    check(sha(HERE / "DESIGN.md") == DESIGN and K == 4, "Design drift")
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)


class History:
    """Reuse only the time-index engine. All vocabularies come from the 32-hour fit."""

    def __init__(self, info):
        self.a, self.b = len(info["auth"]) + 1, len(info["logon"]) + 1
        check(self.a <= 32 and self.b <= 32, "Too many category levels")
        self.width = self.a + self.b + 2
        self.state = Carry()
        self.state.x = np.empty((0, self.width), np.float32)

    def update(self, frame):
        x = np.zeros((len(frame), self.width), np.float32)
        row = np.arange(len(frame))
        auth, logon = (frame[k].to_numpy() for k in ("auth", "logon"))
        check(auth.max() < self.a and logon.max() < self.b, "Invalid code")
        x[row, auth] = 1
        x[row, logon + self.a] = 1
        x[:, -2] = frame["fail"].to_numpy()
        x[:, -1] = frame["src"].to_numpy() == frame["dst"].to_numpy()
        return self.state.encode(frame, x)

    def decode(self, x):
        au = x[:, : self.a].argmax(1)
        lo = x[:, self.a : -2].argmax(1)
        return (au * 64 + lo * 2 + x[:, -2].astype(np.int32)).astype(np.int32)


def marks(frame):
    a, b, c = (frame[k].to_numpy().astype(np.int32) for k in ("auth", "logon", "fail"))
    return 64 * a + 2 * b + c


def pairs(src, dst):
    return (src.astype(np.uint32) << 16) | dst.astype(np.uint32)


def choose(n):
    seed = np.random.default_rng(20261213)
    return np.sort(seed.choice(n, size=min(n, LIMIT), replace=False))


class Training:
    def __init__(self, n, width):
        self.n = n
        self.features = width + 2
        self.take = choose(n)
        m = len(self.take)
        self.messages = np.empty((m, 2, K, self.features), np.float32)
        self.mask = np.empty((m, 2, K), bool)
        self.target = np.empty(m, np.int32)
        self.chosen = np.empty(m, np.uint32)
        self.mark_counts = np.zeros(2048, np.int64)
        self.source = np.zeros(65536, np.int64)
        self.destination = np.zeros(65536, np.int64)
        self.seen = np.zeros(65536, bool)
        self.pairs = np.empty(n, np.uint32)
        self.cursor = 0

    def observe(self, f, enc):
        src = f["src"].to_numpy()
        dst = f["dst"].to_numpy()
        self.seen[src] = True
        self.seen[dst] = True
        remote = np.flatnonzero(src != dst)
        n = len(remote)
        if not n:
            return
        ids = marks(f)
        s, d = src[remote], dst[remote]
        self.source += np.bincount(s, minlength=65536)
        self.destination += np.bincount(d, minlength=65536)
        self.mark_counts += np.bincount(ids[remote], minlength=2048)
        stop = self.cursor + n
        self.pairs[self.cursor : stop] = pairs(s, d)
        lo, hi = np.searchsorted(self.take, [self.cursor, stop])
        q = remote[self.take[lo:hi] - self.cursor]
        if len(q):
            _, self.messages[lo:hi], self.mask[lo:hi] = enc.gather(q)
            self.target[lo:hi] = ids[q]
            self.chosen[lo:hi] = f["id"].to_numpy()[q]
        self.cursor = stop

    def finish(self):
        check(
            self.cursor
            == self.n
            == self.mark_counts.sum()
            == self.source.sum()
            == self.destination.sum(),
            "Fit count",
        )
        check(np.all(self.chosen[1:] > self.chosen[:-1]), "Unordered sample")
        directed, frequency = np.unique(self.pairs, return_counts=True)
        return dict(
            mark_counts=self.mark_counts,
            source=self.source,
            destination=self.destination,
            seen=self.seen,
            directed=directed,
            frequency=frequency,
        )


class Forecaster(nn.Module):
    def __init__(self, width, classes):
        super().__init__()
        self.message = nn.Sequential(
            nn.Linear(width + 2, 32), nn.ReLU(), nn.Linear(32, 32), nn.ReLU()
        )
        self.output = nn.Sequential(nn.Linear(64, 32), nn.ReLU(), nn.Linear(32, classes))

    def forward(self, x, mask):
        pooled = (self.message(x) * mask.unsqueeze(-1)).sum(2) / K
        return self.output(pooled.flatten(1))


def fit(train, seed):
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    levels = np.flatnonzero(train.mark_counts)
    lookup = np.full(2048, -1, np.int64)
    lookup[levels] = np.arange(len(levels))
    inputs = torch.from_numpy(train.messages)
    masks = torch.from_numpy(train.mask)
    y = torch.from_numpy(lookup[train.target])
    check(y.min() >= 0, "Unseen training mark")
    net = Forecaster(train.features - 2, len(levels))
    optim = torch.optim.AdamW(net.parameters(), lr=0.001, weight_decay=0.01)
    losses = []
    for _ in range(8):
        total = 0.0
        for batch in torch.from_numpy(rng.permutation(len(y))).split(512):
            optim.zero_grad(set_to_none=True)
            loss = nn.functional.cross_entropy(net(inputs[batch], masks[batch]), y[batch])
            loss.backward()
            optim.step()
            total += float(loss.detach()) * len(batch)
        losses.append(total / len(y))
    check(all(math.isfinite(x) for x in losses), "Nonfinite loss")
    return net.eval(), losses


class Panel:
    def __init__(self, state, models):
        self.states = state
        self.models = models
        counts = state["mark_counts"]
        self.target = np.full_like(counts, -1)
        seen = counts > 0
        self.target[seen] = np.arange(seen.sum())
        self.n = int(counts.sum())
        self.mass = 1 / (self.n + seen.sum() + 1)
        self.conditional = (counts + 1) / (self.n + seen.sum())
        self.conditional[~seen] = 0
        self.raw = self.conditional * (1 - self.mass)
        self.raw[~seen] = self.mass
        dest = state["destination"]
        self.dest = (dest + 1) / (self.n + np.count_nonzero(dest) + 1)

    def static(self, s, d):
        keys = pairs(s, d)
        stored = self.states["directed"]
        k = np.minimum(len(stored) - 1, np.searchsorted(stored, keys))
        n = self.states["frequency"][k] * (stored[k] == keys)
        return (n + self.dest[d]) / (self.states["source"][s] + 1)

    def recent(self, targets, prior):
        usable = (prior >= 0) & (self.target[np.maximum(0, prior)] >= 0)
        counts = ((targets[:, None, None] == prior) & usable).sum((1, 2))
        probability = (self.conditional[targets] + counts) / (1 + usable.sum((1, 2)))
        return np.where(self.target[targets] < 0, self.mass, probability * (1 - self.mass))

    @torch.inference_mode()
    def evaluate(self, history, enc, f, remote, batch=8192):
        # Current mark indexes the predicted distribution only after the forward pass.
        values = np.empty((len(remote), len(NAMES)), np.float32)
        if not len(remote):
            return values
        truth = marks(f)[remote]
        s = f["src"].to_numpy()[remote]
        d = f["dst"].to_numpy()[remote]
        values[:, 0] = -np.log(self.raw[truth])
        values[:, 2] = -np.log(self.static(s, d))
        decoded = history.decode(enc.current)
        decoded[enc.current[:, -1] != 0] = -1
        for offset in range(0, len(remote), batch):
            sl = slice(offset, offset + batch)
            q = remote[sl]
            ids = enc.index[q]
            prior = decoded[np.maximum(ids, 0)]
            prior[ids < 0] = -1
            values[sl, 1] = -np.log(self.recent(truth[sl], prior))
            _, messages, mask = enc.gather(q)
            args = torch.from_numpy(messages), torch.from_numpy(mask)
            classes = self.target[truth[sl]]
            select = torch.from_numpy(np.maximum(0, classes))[:, None]
            for j, model in enumerate(self.models, 3):
                lp = nn.functional.log_softmax(model(*args), dim=1).gather(1, select)
                loss = -lp.numpy().ravel().astype(np.float64) - math.log1p(-self.mass)
                loss[classes < 0] = -math.log(self.mass)
                values[sl, j] = loss
        check(np.isfinite(values).all() and (values >= 0).all(), "Invalid surprise")
        return values


def prepare(stream: Stream, folder: Path, fit_end=FIT, pilot=False):
    n = stream.info["windows"]["fit"]["remote"]
    if pilot:
        n = sum(
            int(((f["tick"] < fit_end) & (f["src"] != f["dst"])).sum()) for f in stream.chunks(0)
        )
    history = History(stream.info)
    data = Training(n, history.width)
    folder.mkdir(exist_ok=True, parents=True)
    for day in range(1 + (fit_end - 1) // 86400):
        for f in stream.chunks(day):
            stop = int(np.searchsorted(f["tick"].to_numpy(), fit_end))
            if stop:
                initial = f[:stop]
                data.observe(initial, history.update(initial))
            if stop < len(f):
                break
    state = data.finish()
    receipt = dict(
        n=n,
        targets=len(data.take),
        classes=int(np.count_nonzero(data.mark_counts)),
        positionHash=hashlib.sha256(data.chosen.astype("<u4").tobytes()).hexdigest(),
        width=history.width,
        models={},
        pilot=pilot,
    )
    np.savez_compressed(folder / "statistics.npz", **state)
    np.savez_compressed(folder / "trained.npz", **vars(history.state))
    receipt["statistics"] = sha(folder / "statistics.npz")
    receipt["trained"] = sha(folder / "trained.npz")
    for seed in SEEDS:
        model, losses = fit(data, seed)
        path = folder / f"graph-{seed}.npz"
        np.savez(path, **{k: v.detach().numpy() for k, v in model.state_dict().items()})
        receipt["models"][str(seed)] = dict(sha=sha(path), losses=losses)
        print("Fit", seed, round(losses[-1], 5), flush=True)
    save(folder / "fit.json", receipt)
    return receipt


def restore_state(history, path, pin):
    check(sha(path) == pin, "State changed")
    with np.load(path, allow_pickle=False) as raw:
        check(set(raw.files) == set(vars(history.state)), "State layout")
        for k in raw.files:
            setattr(history.state, k, raw[k] if k != "last" else int(raw[k]))


def restored(info, folder, pilot=False):
    receipt = json.loads((folder / "fit.json").read_bytes())
    check(receipt["pilot"] == pilot, "Pilot/production boundary")
    history = History(info)
    check(history.width == receipt["width"], "Width mismatch")
    restore_state(history, folder / "trained.npz", receipt["trained"])
    check(sha(folder / "statistics.npz") == receipt["statistics"], "Changed fit statistics")
    with np.load(folder / "statistics.npz", allow_pickle=False) as raw:
        state = {k: raw[k] for k in raw.files}
    models = []
    for seed in SEEDS:
        path = folder / f"graph-{seed}.npz"
        check(sha(path) == receipt["models"][str(seed)]["sha"], "Changed weights")
        net = Forecaster(history.width, receipt["classes"])
        with np.load(path, allow_pickle=False) as raw:
            net.load_state_dict({k: torch.from_numpy(raw[k]) for k in raw.files}, strict=True)
        models.append(net.eval())
    return history, Panel(state, models)
