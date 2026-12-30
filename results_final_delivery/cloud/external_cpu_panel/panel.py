"""Hosted CPU BF16 panel. No fitting; no local inference. Only 11 features reach the encoder."""
from pathlib import Path
import hashlib
import json
import os
import platform
import sys
import time
import numpy as np

ID_SHA = "16573b34315de9a728f62552e2e9d6f69271253577fa48344ac8a33fdaf8e0b4"
TEST_SHA = "fea7b88340dd7605fe524139d3deb649137ce8bf43a950f0c3e4bc3f1e81481e"
MANIFEST_SHA = "831b248179366f3d70ef0e7c79f3de6a0103a0b760e1bd9854d45a6106a3786e"


def panel_indices(n):
    if n != 90000:
        raise ValueError("Unexpected public synthetic test geometry")
    return np.sort(np.random.Generator(np.random.PCG64(20261124)).choice(n, 512, replace=False))


def id_digest(ids):
    return hashlib.sha256("".join(f"{v}\n" for v in ids).encode()).hexdigest()


def run(work, dataset, out):
    if not Path("/kaggle/working").is_dir() or not os.environ.get("KAGGLE_KERNEL_RUN_TYPE"):
        raise RuntimeError("Actual hosted Kaggle execution required")
    import cloud_replay as cr
    import polars as pl
    p, r, torch = cr.pilot, cr.protocol, cr.torch
    if torch.cuda.is_available():
        raise RuntimeError("Expected CPU-only worker")
    started = time.monotonic()
    out.mkdir(exist_ok=False)
    assert r.digest(dataset/"manifest.json") == MANIFEST_SHA and r.digest(dataset/"test.parquet") == TEST_SHA
    raw = pl.read_parquet(dataset/"test.parquet", columns=[*r.METADATA, *r.FEATURE_COLS])
    assert raw.select(r.KEYS).equals(raw.sort("timestamp","event_id").select(r.KEYS))
    panel = raw[panel_indices(raw.height)]
    assert id_digest(panel["event_id"]) == ID_SHA and panel["event_id"].n_unique() == 512
    base, release = work / "base", work / "release"
    p.verify_pinned_files(release, base)
    r.verify(work / "tuned_pointer_head.safetensors")
    ck = p.Checkpoint(str(release))
    assert ck.meta.base == "Qwen/Qwen3.5-0.8B-Base" and ck.meta.base_revision == p.BASE
    ck.meta.base, ck.meta.base_revision = str(base), None
    class CPU(cr.Scorer):
        def __init__(self):
            self.tuned_state = cr.load_file(work / "tuned_pointer_head.safetensors", device="cpu")
            self.tok, self.model = ck.load("cpu", p.LoadOptions(dtype=torch.bfloat16, merge=True, backend="torch", attn="sdpa"))
            self.model.requires_grad_(False).eval()
            self.tuned = self.tuned_head(self.model)
    torch.set_num_threads(min(4, len(os.sched_getaffinity(0))))
    scorer = CPU()
    assert all(x.dtype == torch.float32 for head in (scorer.model.head, scorer.tuned) for x in head.parameters())
    feature_only = panel.select(r.FEATURE_COLS)
    preds = []
    for i in range(0, panel.height, 16):
        # canonical_probe iterates one encoding at a time using head(h[d],h[o]).
        pair = scorer.canonical_probe(scorer.encode(feature_only.slice(i,16)))
        if not np.isfinite(pair).all() or not ((pair >= 0) & (pair <= 1)).all():
            raise ValueError("invalid frozen scores")
        preds.append(pair)
        print("Completed", i + len(pair), "of 512 fixed rows", flush=True)
    scores = np.vstack(preds)
    assert scores.shape == (512,2)
    df = panel.select(r.METADATA).with_columns(pl.Series("released_score", scores[:,0]), pl.Series("tuned_score", scores[:,1]))
    df.write_parquet(out/"predictions.parquet")
    r.dump_new(out/"completion.json", {"status":"complete", "rows":df.height,"seed":20261124, "selection_ids_sha256":ID_SHA,
        "provider":"Kaggle", "kind":os.environ["KAGGLE_KERNEL_RUN_TYPE"], "platform":platform.platform(), "torch":torch.__version__,
        "cpu_threads":torch.get_num_threads(), "hardware":"CPU", "backbone":"bfloat16", "heads":"float32", "batch":1,
        "release_revision":p.RELEASE, "base_revision":p.BASE, "upstream_revision":p.SOURCE, "question":r.QUESTION,
        "head_sha256":r.PINS["tuned_pointer_head.safetensors"],"test_sha256":TEST_SHA,"prepared_manifest_sha256":MANIFEST_SHA,
        "protocol_sha256":r.digest(work/"PROTOCOL.md"), "panel_code_sha256":r.digest(Path(__file__)),
        "features":r.FEATURE_COLS, "predictions_sha256":r.digest(out/"predictions.parquet"), "seconds":time.monotonic()-started})


if __name__ == "__main__":
    run(*map(Path,sys.argv[1:]))
