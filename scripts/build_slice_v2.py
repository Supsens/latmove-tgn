"""Build the v2 LANL slice from stream-sampled real dump lines (memory-lean).

Inputs (produced by streaming the public LANL mirror through awk samplers that
keep every red-team edge and deterministically subsample benign traffic):
  data/raw/auth_final.csv    auth.txt lines + ",label" appended
  data/raw/flows_final.csv   flows.txt lines (all benign)
  data/raw/redteam.txt.gz    public red-team ground truth

Output: data/processed/lanl_slice.npz — same schema as v1 plus `etype`
(0=Kerberos, 1=NTLM, 2=other auth, 3=netflow) for protocol-aware display.

Two-pass: first count rows, then fill preallocated numpy arrays, so a
4M-event slice builds in well under 1 GB of RAM.
"""

from __future__ import annotations

import gzip
import json
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.data.preprocess import strict_time_splits, time_splits  # noqa: E402
from src.data.schema import FEAT_DIM, KIND_AUTH, KIND_FLOW  # noqa: E402

RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "processed"

ETYPE_KERBEROS = 0
ETYPE_NTLM = 1
ETYPE_AUTH_OTHER = 2
ETYPE_FLOW = 3

WELLKNOWN = {80.0, 443.0, 22.0, 53.0, 445.0, 139.0, 3389.0, 88.0}


def _count_lines(path: Path) -> int:
    n = 0
    with path.open("rb") as f:
        for _ in f:
            n += 1
    return n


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


def build() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    auth_path = RAW / "auth_final.csv"
    flow_path = RAW / "flows_final.csv"
    if not auth_path.exists():
        raise FileNotFoundError(f"missing {auth_path} — run the streaming sampler first")

    n_auth = _count_lines(auth_path)
    n_flow = _count_lines(flow_path) if flow_path.exists() else 0
    n = n_auth + n_flow
    print(f"rows: auth={n_auth:,} flows={n_flow:,} total={n:,}", flush=True)

    t = np.zeros(n, dtype=np.int64)
    feat = np.zeros((n, FEAT_DIM), dtype=np.float32)
    y = np.zeros(n, dtype=np.int8)
    etype = np.zeros(n, dtype=np.int8)
    # host name interning
    name_to_id: dict[str, int] = {}
    src_id = np.zeros(n, dtype=np.int32)
    dst_id = np.zeros(n, dtype=np.int32)

    def hid(name: str) -> int:
        i = name_to_id.get(name)
        if i is None:
            i = len(name_to_id)
            name_to_id[name] = i
        return i

    k = 0
    with auth_path.open("r", encoding="utf-8", errors="replace") as f:
        for line in f:
            parts = line.rstrip("\n").split(",")
            if len(parts) < 10:
                continue
            try:
                tt = int(parts[0])
                yy = int(parts[-1])
            except ValueError:
                continue
            t[k] = tt
            src_id[k] = hid(parts[3])
            dst_id[k] = hid(parts[4])
            success = 1.0 if parts[8].lower().startswith("success") else 0.0
            feat[k, 0] = float(KIND_AUTH)
            feat[k, 4] = success
            y[k] = yy
            at = parts[5]
            etype[k] = ETYPE_KERBEROS if at == "Kerberos" else ETYPE_NTLM if at == "NTLM" else ETYPE_AUTH_OTHER
            k += 1
    n_auth_kept = k
    mal = int(y[:k].sum())
    print(f"auth parsed={n_auth_kept:,} malicious={mal:,}", flush=True)

    if flow_path.exists():
        with flow_path.open("r", encoding="utf-8", errors="replace") as f:
            for line in f:
                parts = line.rstrip("\n").split(",")
                if len(parts) < 9:
                    continue
                try:
                    tt = int(parts[0])
                except ValueError:
                    continue
                t[k] = tt
                src_id[k] = hid(parts[2])
                dst_id[k] = hid(parts[4])
                try:
                    dur = max(float(parts[1]), 0.0)
                except ValueError:
                    dur = 0.0
                try:
                    proto = float(parts[6])
                except ValueError:
                    proto = 0.0
                try:
                    nb = max(float(parts[8]), 0.0)
                except ValueError:
                    nb = 0.0
                feat[k, 0] = float(KIND_FLOW)
                feat[k, 1] = math.log1p(nb)
                feat[k, 2] = math.log1p(dur)
                feat[k, 3] = proto / 256.0
                feat[k, 4] = 1.0
                feat[k, 5] = 1.0 if _port_num(parts[5]) in WELLKNOWN else 0.0
                etype[k] = ETYPE_FLOW
                k += 1
    n_flow_kept = k - n_auth_kept
    print(f"flows parsed={n_flow_kept:,}", flush=True)

    t = t[:k]
    feat = feat[:k]
    y = y[:k]
    etype = etype[:k]
    src_id = src_id[:k]
    dst_id = dst_id[:k]

    order = np.argsort(t, kind="mergesort")
    t = t[order]
    src_id = src_id[order]
    dst_id = dst_id[order]
    feat = feat[order]
    y = y[order]
    etype = etype[order]

    names = [None] * len(name_to_id)
    for nm, i in name_to_id.items():
        names[i] = nm
    # `split` is the strict single-boundary split — the only one we quote.
    # `split_legacy` reproduces the leaky v1 label-aware split for comparison.
    split = strict_time_splits(t)
    split_legacy = time_splits(t, y)

    out = OUT / "lanl_slice.npz"
    np.savez_compressed(
        out,
        t=t,
        src=src_id,
        dst=dst_id,
        feat=feat,
        y=y,
        split=split,
        split_legacy=split_legacy,
        etype=etype,
        names=np.asarray(names, dtype=object),
    )

    red_rows = []
    with gzip.open(RAW / "redteam.txt.gz", "rt", encoding="utf-8") as f:
        for line in f:
            parts = line.strip().split(",")
            if len(parts) >= 4:
                red_rows.append({"t": int(parts[0]), "user": parts[1], "src": parts[2], "dst": parts[3]})

    meta = {
        "dataset": "LANL Comprehensive Multi-Source Cyber-Security Events (public, doi:10.17021/1179829)",
        "n_events": int(k),
        "n_nodes": len(names),
        "n_malicious": int(y.sum()),
        "feat_dim": FEAT_DIM,
        "t_min": int(t.min()) if k else None,
        "t_max": int(t.max()) if k else None,
        "n_train": int((split == 0).sum()),
        "n_val": int((split == 1).sum()),
        "n_test": int((split == 2).sum()),
        "malicious_train": int(((split == 0) & (y == 1)).sum()),
        "malicious_val": int(((split == 1) & (y == 1)).sum()),
        "malicious_test": int(((split == 2) & (y == 1)).sum()),
        "n_redteam_file": len(red_rows),
        "auth_kept": int(n_auth_kept),
        "flow_kept": int(n_flow_kept),
        "split": "strict_time_splits(0.50/0.20/0.30) — one wall-clock boundary for all events",
        "t_train_end": int(t[(split == 0).sum()]) if (split == 0).any() else None,
        "t_val_end": int(t[(split <= 1).sum()]) if (split <= 1).any() else None,
        "leak_check_positives_before_first_test_negative": int(
            (t[(split == 2) & (y == 1)] < t[(split == 2) & (y == 0)].min()).sum()
        )
        if ((split == 2) & (y == 0)).any() and ((split == 2) & (y == 1)).any()
        else 0,
    }
    (OUT / "meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    (OUT / "redteam.json").write_text(json.dumps(red_rows) + "\n", encoding="utf-8")
    print(json.dumps(meta, indent=2), flush=True)


if __name__ == "__main__":
    build()
