"""Inductive, finite-neighborhood temporal graph detector. All scoring is CPU/local."""
from __future__ import annotations

import hashlib
import json
from collections import defaultdict, deque
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import polars as pl
import torch
from torch import nn


FIELDS = ("timestamp", "source_host", "destination_host", "authentication_type", "logon_type", "success")
K, HIDDEN = 4, 32
AGE_SCALE = float(np.log1p(86400))
FORMAT = "temporal-shadow-v1"


def sha(path):
    with Path(path).open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def raw(frame):
    if not set(FIELDS) <= set(frame.columns) or not frame.height:
        raise ValueError("Nonempty observations with all required fields expected")
    f = frame.select(FIELDS)
    if (not f.schema["timestamp"].is_integer() or f.schema["success"] != pl.Boolean
            or any(f.schema[c] != pl.String for c in FIELDS[1:5])
            or any(f.null_count().row(0))):
        raise ValueError("Invalid authentication record types or nulls")
    ts = f["timestamp"].cast(pl.Int64, strict=True).to_numpy()
    if np.any(ts < 0) or np.any(ts[1:] < ts[:-1]):
        raise ValueError("Require nonnegative nondecreasing timestamps in seconds")
    if f.select(pl.any_horizontal([pl.col(c).str.strip_chars() == "" for c in FIELDS[1:5]]).any()).item():
        raise ValueError("Empty host or category")
    return f


def norm(value):
    return value.strip().casefold()


@dataclass(frozen=True)
class Vocabulary:
    auth: tuple[str, ...]
    logon: tuple[str, ...]

    @classmethod
    def fit(cls, frame):
        f = raw(frame)
        return cls(*(tuple(sorted({norm(v) for v in f[c].unique()})) for c in FIELDS[3:5]))

    @property
    def width(self):
        return len(self.auth) + len(self.logon) + 4


@dataclass
class Encoded:
    current: np.ndarray
    time: np.ndarray
    index: np.ndarray
    role: np.ndarray

    def gather(self, ids):
        idx = self.index[ids]
        mask = idx >= 0
        safe = np.maximum(idx, 0)
        age = np.log1p(np.maximum(self.time[ids, None, None] - self.time[safe], 0)) / AGE_SCALE
        msg = np.concatenate((self.current[safe], self.role[ids, ..., None],
                              age[..., None].astype(np.float32)), axis=-1)
        msg *= mask[..., None]
        return self.current[ids], msg, mask


def encode(frame, vocab):
    """Index only earlier incident messages, batching ties before committing them.

    Within tied earlier events, rank lexically by normalized semantic content and
    signed endpoint role. Exact ties have identical messages; identifiers never
    decide which messages are retained by the four-slot cap.
    """
    f = raw(frame)
    t = f["timestamp"].cast(pl.Int64).to_numpy()
    src, dst, auth, logon = (f[c].to_list() for c in FIELDS[1:5])
    n = len(t)
    maps = [{name: i+1 for i, name in enumerate(names)} for names in (vocab.auth, vocab.logon)]
    au = np.array([maps[0].get(norm(v), 0) for v in auth], dtype=np.int32)
    lo = np.array([maps[1].get(norm(v), 0) for v in logon], dtype=np.int32)
    fail = ~f["success"].to_numpy()
    loop = (f["source_host"] == f["destination_host"]).to_numpy()
    x = np.zeros((n, vocab.width), np.float32)
    ids = np.arange(n)
    x[ids, au] = 1
    x[ids, len(vocab.auth)+1+lo] = 1
    x[:, -2], x[:, -1] = fail, loop
    index = np.full((n, 2, K), -1, np.int32)
    role = np.zeros((n, 2, K), np.int8)
    history = defaultdict(lambda: deque(maxlen=K))
    ends = np.r_[np.flatnonzero(t[1:] != t[:-1])+1, n]
    start = 0
    for end in ends:
        pending = defaultdict(list)
        for i in range(start, end):
            for side, host in enumerate((src[i], dst[i])):
                for k, (prior, direction) in enumerate(history[host]):
                    index[i, side, k], role[i, side, k] = prior, direction
            key = (int(au[i]), int(lo[i]), bool(fail[i]), bool(loop[i]))
            pending[src[i]].append((key, 0 if loop[i] else 1, i))
            if not loop[i]:
                pending[dst[i]].append((key, -1, i))
        for host, incoming in pending.items():
            history[host].extend((i, direction) for _, direction, i in sorted(incoming))
        start = int(end)
    return Encoded(x, t, index, role)


class TemporalNet(nn.Module):
    """Shared continuous-time directed edge message encoder; separate endpoint pools."""

    def __init__(self, width, graph=True):
        super().__init__()
        self.graph = graph
        self.message = nn.Sequential(nn.Linear(width+2, HIDDEN), nn.ReLU(),
                                     nn.Linear(HIDDEN, HIDDEN), nn.ReLU())
        self.head = nn.Sequential(nn.Linear(width+2*HIDDEN, HIDDEN), nn.ReLU(), nn.Linear(HIDDEN, 1))

    def forward(self, current, messages, mask):
        if self.graph:
            # Fixed denominator preserves evidence of how many of the K slots were occupied.
            context = (self.message(messages) * mask.unsqueeze(-1)).sum(2) / K
            context = context.flatten(1)
        else:
            context = current.new_zeros((len(current), 2*HIDDEN))
        return self.head(torch.cat([current, context], dim=1)).squeeze(1)


def tensors(enc, ids):
    return tuple(torch.from_numpy(x) for x in enc.gather(np.asarray(ids)))


def predict(net, enc, ids):
    net.eval()
    ids = np.asarray(ids)
    scores = []
    with torch.inference_mode():
        for start in range(0, len(ids), 512):
            scores.append(torch.sigmoid(net(*tensors(enc, ids[start:start+512]))).numpy())
    return np.concatenate(scores).astype(np.float64)


@dataclass
class Detector:
    net: TemporalNet
    vocab: Vocabulary
    metadata: dict


def freeze_detector(directory, net, vocab, threshold, semantics):
    directory = Path(directory)
    if not net.graph or semantics not in ("inclusive", "strict") or not 0 <= threshold <= 1:
        raise ValueError("Invalid graph candidate or threshold")
    directory.mkdir(parents=True, exist_ok=True)
    if any((directory / n).exists() for n in ("weights.npz", "model.json")):
        raise FileExistsError("Refusing to overwrite a frozen checkpoint")
    path = directory / "weights.npz"
    np.savez(path, **{k: v.detach().cpu().numpy() for k, v in net.state_dict().items()})
    metadata = dict(format=FORMAT, model_sha256=sha(path), auth_vocab=vocab.auth, logon_vocab=vocab.logon,
                    threshold=float(threshold), threshold_semantics=semantics, history_slots=K, hidden_width=HIDDEN,
                    current="one-hot auth (OOV first), one-hot logon (OOV first), failure, self_loop",
                    history="last four strictly earlier incident edges per endpoint; each message=current+signed prior role+log1p(age_seconds)/log1p(86400); sum masked shared MLP / 4",
                    roles="previously source +1; previously destination -1; prior self loop 0, once",
                    normalization="strip and casefold categories, exact opaque endpoints; no learned continuous scaling",
                    use="research shadow only; not calibrated probabilities or verified incidents")
    (directory / "model.json").write_text(json.dumps(metadata, indent=2)+"\n", encoding="utf-8")


def load_detector(directory):
    directory = Path(directory)
    meta = json.loads((directory / "model.json").read_text(encoding="utf-8"))
    path = directory / "weights.npz"
    if (meta["format"] != FORMAT or meta["model_sha256"] != sha(path)
            or meta["history_slots"] != K or meta["hidden_width"] != HIDDEN
            or meta["threshold_semantics"] not in ("strict", "inclusive") or not 0 <= meta["threshold"] <= 1):
        raise ValueError("Invalid checkpoint identity, architecture, or decision rule")
    cats = [tuple(meta[key]) for key in ("auth_vocab", "logon_vocab")]
    if any(not x or tuple(sorted(set(x))) != x or len(x)>4096 or any(norm(v)!=v for v in x) for x in cats):
        raise ValueError("Invalid vocabulary")
    v = Vocabulary(*cats)
    model = TemporalNet(v.width, True)
    with np.load(path, allow_pickle=False) as archive:
        params = model.state_dict()
        if set(archive.files) != set(params):
            raise ValueError("Checkpoint parameter names differ")
        for name, param in params.items():
            arr = archive[name]
            if arr.shape != tuple(param.shape) or arr.dtype != np.float32 or not np.isfinite(arr).all():
                raise ValueError("Invalid checkpoint tensor")
            params[name] = torch.from_numpy(arr)
        model.load_state_dict(params)
    return Detector(model.eval(), v, meta)


def score_events(detector, frame, *, warmup=None):
    """Return per-input-row scores and shadow flags, starting cold or from raw warmup."""
    target = raw(frame)
    start = 0
    if warmup is not None:
        prior = raw(warmup)
        if prior["timestamp"][-1] >= target["timestamp"][0]:
            raise ValueError("Warmup must end strictly before target")
        start = prior.height
        target = pl.concat([prior, target], how="vertical_relaxed")
    enc = encode(target, detector.vocab)
    scores = predict(detector.net, enc, np.arange(start, target.height))
    thresh = detector.metadata["threshold"]
    return scores, (scores >= thresh if detector.metadata["threshold_semantics"] == "inclusive" else scores > thresh)
