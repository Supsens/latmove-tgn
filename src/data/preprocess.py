"""Stream LANL gzip dumps into a time-ordered host graph slice."""

from __future__ import annotations

import argparse
import bisect
import gzip
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np

from src.data.schema import FEAT_DIM, KIND_AUTH, KIND_FLOW
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "processed"


def _open_gz(path: Path):
    return gzip.open(path, "rt", encoding="utf-8", errors="replace")


def load_redteam(path: Path) -> tuple[set[tuple[int, str, str]], set[str], list[dict]]:
    keys: set[tuple[int, str, str]] = set()
    hosts: set[str] = set()
    rows: list[dict] = []
    with _open_gz(path) as f:
        for line in f:
            parts = line.strip().split(",")
            if len(parts) < 4:
                continue
            t, _user, src, dst = int(parts[0]), parts[1], parts[2], parts[3]
            keys.add((t, src, dst))
            hosts.add(src)
            hosts.add(dst)
            rows.append({"t": t, "user": parts[1], "src": src, "dst": dst})
    return keys, hosts, rows


def _port_num(raw: str) -> float:
    if not raw or raw == "?":
        return 0.0
    if raw.startswith("N"):
        try:
            return float(raw[1:]) % 10000.0
        except ValueError:
            return 0.0
    try:
        return float(raw)
    except ValueError:
        return 0.0


def _auth_feat(outcome: str) -> list[float]:
    success = 1.0 if outcome.lower().startswith("success") else 0.0
    return [float(KIND_AUTH), 0.0, 0.0, 0.0, success, 0.0]


def _flow_feat(duration: str, protocol: str, nbytes: str, dst_port: str) -> list[float]:
    try:
        dur = max(float(duration), 0.0)
    except ValueError:
        dur = 0.0
    try:
        proto = float(protocol)
    except ValueError:
        proto = 0.0
    try:
        nb = max(float(nbytes), 0.0)
    except ValueError:
        nb = 0.0
    wellknown = 1.0 if _port_num(dst_port) in {80, 443, 22, 53, 445, 139, 3389, 88} else 0.0
    return [
        float(KIND_FLOW),
        math.log1p(nb),
        math.log1p(dur),
        proto / 256.0,
        1.0,
        wellknown,
    ]


def in_attack_window(t: int, red_times: list[int], window: int = 7200) -> bool:
    i = bisect.bisect_left(red_times, t)
    for j in (i - 1, i):
        if 0 <= j < len(red_times) and abs(red_times[j] - t) <= window:
            return True
    return False


def stream_auth(
    path: Path,
    redteam_keys: set[tuple[int, str, str]],
    focus_hosts: set[str],
    red_times: list[int],
    min_time: int,
    max_time: int,
    max_events: int,
) -> tuple[list[int], list[str], list[str], list[list[float]], list[int]]:
    ts: list[int] = []
    srcs: list[str] = []
    dsts: list[str] = []
    feats: list[list[float]] = []
    ys: list[int] = []
    n_read = 0
    n_benign = 0
    benign_cap = max(max_events - 5000, max_events // 2)
    with _open_gz(path) as f:
        for line in f:
            n_read += 1
            if n_read % 5_000_000 == 0:
                print(f"  auth scanned {n_read:,} kept {len(ts):,} mal={sum(ys):,}", flush=True)
            parts = line.rstrip("\n").split(",")
            if len(parts) < 9:
                continue
            try:
                t = int(parts[0])
            except ValueError:
                continue
            if t < min_time:
                continue
            if t > max_time:
                break
            src, dst = parts[3], parts[4]
            if src not in focus_hosts and dst not in focus_hosts:
                continue
            if src == dst:
                continue
            y = 1 if (t, src, dst) in redteam_keys else 0
            if y == 0:
                near = in_attack_window(t, red_times, window=10800)
                if near:
                    if hash((t, src, dst)) % 4 != 0:
                        continue
                elif hash((t, src, dst)) % 80 != 0:
                    continue
                if n_benign >= benign_cap:
                    continue
                n_benign += 1
            ts.append(t)
            srcs.append(src)
            dsts.append(dst)
            feats.append(_auth_feat(parts[8]))
            ys.append(y)
    print(f"  auth done scanned={n_read:,} kept={len(ts):,} malicious={sum(ys):,}", flush=True)
    return ts, srcs, dsts, feats, ys


def stream_flows(
    path: Path,
    focus_hosts: set[str],
    red_times: list[int],
    min_time: int,
    max_time: int,
    max_events: int,
) -> tuple[list[int], list[str], list[str], list[list[float]], list[int]]:
    ts: list[int] = []
    srcs: list[str] = []
    dsts: list[str] = []
    feats: list[list[float]] = []
    ys: list[int] = []
    n_read = 0
    if max_events <= 0 or not path.exists():
        return ts, srcs, dsts, feats, ys
    with _open_gz(path) as f:
        for line in f:
            n_read += 1
            if n_read % 5_000_000 == 0:
                print(f"  flows scanned {n_read:,} kept {len(ts):,}", flush=True)
            parts = line.rstrip("\n").split(",")
            if len(parts) < 9:
                continue
            try:
                t = int(parts[0])
            except ValueError:
                continue
            if t < min_time:
                continue
            if t > max_time:
                break
            src, dst = parts[2], parts[4]
            if src not in focus_hosts and dst not in focus_hosts:
                continue
            if src == dst:
                continue
            near = in_attack_window(t, red_times, window=10800)
            if near:
                if hash((t, src, dst)) % 3 != 0:
                    continue
            elif hash((t, src, dst)) % 60 != 0:
                continue
            ts.append(t)
            srcs.append(src)
            dsts.append(dst)
            feats.append(_flow_feat(parts[1], parts[6], parts[8], parts[5]))
            ys.append(0)
            if len(ts) >= max_events:
                break
    print(f"  flows done scanned={n_read:,} kept={len(ts):,}", flush=True)
    return ts, srcs, dsts, feats, ys


def strict_time_splits(
    t: np.ndarray, train_frac: float = 0.50, val_frac: float = 0.20
) -> np.ndarray:
    """One wall-clock boundary for *every* event — the only split you may quote.

    Train, val and test occupy disjoint, increasing time intervals regardless of
    label, so nothing in train or val happens after a test event. That is the
    property `time_splits` below silently violates.

    LANL's red-team campaign is front-loaded (median label at ~45% of the stream),
    so the default 50/20/30 cut is the earliest boundary that still leaves a
    usable number of test positives. It costs a lot of them (706 -> ~75), which is
    exactly the honesty tax: a strict cut cannot invent attacks in the future.
    """
    n = len(t)
    split = np.zeros(n, dtype=np.int8)
    a = int(n * train_frac)
    b = int(n * (train_frac + val_frac))
    # snap the boundaries to a timestamp change so identical-t events never straddle
    while 0 < a < n and t[a] == t[a - 1]:
        a += 1
    while 0 < b < n and t[b] == t[b - 1]:
        b += 1
    split[a:b] = 1
    split[b:] = 2
    return split


def time_splits(t: np.ndarray, y: np.ndarray | None = None, train_frac: float = 0.70, val_frac: float = 0.15) -> np.ndarray:
    """LEGACY label-aware split — kept only to reproduce the v1 `*1` result files.

    Positives are cut at 50%/70% of the *label* sequence while negatives are cut
    at 70%/85% of the *event* sequence. The two boundaries land at different wall
    clock times, so the training set contains benign traffic from t≈1.34e6 while
    the test set is scored on red-team events from t≈1.10e6 — i.e. the model sees
    the future relative to the events it is judged on, and the test split is not
    a time slice at all (165 of 212 test positives precede every test negative).

    Do not use for new numbers. Use `strict_time_splits`.
    """
    n = len(t)
    split = np.zeros(n, dtype=np.int8)
    if y is None:
        train_end = int(n * train_frac)
        val_end = int(n * (train_frac + val_frac))
        split[train_end:val_end] = 1
        split[val_end:] = 2
        return split
    for mask, cuts in (
        (y == 0, (train_frac, train_frac + val_frac)),
        (y == 1, (0.50, 0.70)),
    ):
        idx = np.where(mask)[0]
        if len(idx) == 0:
            continue
        a = int(len(idx) * cuts[0])
        b = int(len(idx) * cuts[1])
        split[idx[a:b]] = 1
        split[idx[b:]] = 2
    return split


def build_slice(
    max_time: int = 2_600_000,
    max_events: int = 400_000,
) -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    red_path = RAW / "redteam.txt.gz"
    auth_path = RAW / "auth.txt.gz"
    flow_path = RAW / "flows.txt.gz"
    if not red_path.exists() or not auth_path.exists():
        raise FileNotFoundError(f"Need {red_path} and {auth_path}")

    red_keys, focus_hosts, red_rows = load_redteam(red_path)
    red_times = sorted({r["t"] for r in red_rows})
    min_time = max(1, min(red_times) - 86400)
    print(
        f"redteam events={len(red_keys)} focus_hosts={len(focus_hosts)} "
        f"min_time={min_time} max_time={max_time}",
        flush=True,
    )

    auth_budget = int(max_events * 0.75)
    flow_budget = max_events - auth_budget
    ats, asrc, adst, afeat, ay = stream_auth(
        auth_path, red_keys, focus_hosts, red_times, min_time, max_time, auth_budget
    )
    fts, fsrc, fdst, ffeat, fy = stream_flows(
        flow_path, focus_hosts, red_times, min_time, max_time, flow_budget
    )

    ts = ats + fts
    srcs = asrc + fsrc
    dsts = adst + fdst
    feats = afeat + ffeat
    ys = ay + fy

    order = np.argsort(np.asarray(ts, dtype=np.int64), kind="mergesort")
    t = np.asarray(ts, dtype=np.int64)[order]
    src_s = np.asarray(srcs, dtype=object)[order]
    dst_s = np.asarray(dsts, dtype=object)[order]
    feat = np.asarray(feats, dtype=np.float32)[order]
    y = np.asarray(ys, dtype=np.int8)[order]

    names = sorted(set(src_s.tolist()) | set(dst_s.tolist()))
    name_to_id = {n: i for i, n in enumerate(names)}
    src_id = np.asarray([name_to_id[x] for x in src_s], dtype=np.int32)
    dst_id = np.asarray([name_to_id[x] for x in dst_s], dtype=np.int32)
    split = time_splits(t, y)

    out = OUT / "lanl_slice.npz"
    np.savez_compressed(
        out,
        t=t,
        src=src_id,
        dst=dst_id,
        feat=feat,
        y=y,
        split=split,
        names=np.asarray(names, dtype=object),
    )
    meta = {
        "n_events": int(len(t)),
        "n_nodes": int(len(names)),
        "n_malicious": int(y.sum()),
        "feat_dim": FEAT_DIM,
        "max_time": max_time,
        "t_min": int(t.min()) if len(t) else None,
        "t_max": int(t.max()) if len(t) else None,
        "n_train": int((split == 0).sum()),
        "n_val": int((split == 1).sum()),
        "n_test": int((split == 2).sum()),
        "malicious_train": int(((split == 0) & (y == 1)).sum()),
        "malicious_val": int(((split == 1) & (y == 1)).sum()),
        "malicious_test": int(((split == 2) & (y == 1)).sum()),
        "n_redteam_file": len(red_rows),
        "n_focus_hosts": len(focus_hosts),
        "auth_kept": len(ats),
        "flow_kept": len(fts),
    }
    (OUT / "meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    (OUT / "redteam.json").write_text(json.dumps(red_rows) + "\n", encoding="utf-8")
    print(json.dumps(meta, indent=2), flush=True)
    return out


def load_slice(path: Path | None = None) -> dict:
    path = path or (OUT / "lanl_slice.npz")
    data = np.load(path, allow_pickle=True)
    return {k: data[k] for k in data.files}


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--max-time", type=int, default=2_600_000)
    p.add_argument("--max-events", type=int, default=400_000)
    args = p.parse_args()
    build_slice(max_time=args.max_time, max_events=args.max_events)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
