"""Private cloud replay; staged public weights, frozen heads, held-out scores."""

import argparse
import copy
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import platform
import sys
import time
import zipfile

import numpy as np
import polars as pl
from scipy.stats import spearmanr
from sklearn.metrics import average_precision_score

import run_replay as protocol
import run_kev_pointer_pilot as pilot
from safetensors.torch import load_file


torch = pilot.torch
PACKAGE_SHA = "7ff3e790787144889eb1e8e291fed4ee525e24c04dfc4be9f0fdc7fb84300f08"
SOURCE_DIR = Path(__file__).resolve().parent
CHUNK = 4096
BUDGET = 1000
TESTRUN_BATCHES = (8, 16, 32, 64)


def available_package(input_root):
    packages = [p for p in input_root.rglob("portable-flow-inputs.bin") if protocol.digest(p) == PACKAGE_SHA]
    if len(packages) != 1:
        raise RuntimeError(f"Expected one verified prepared input archive, located {len(packages)}")
    return packages[0]


def read_archive(archive_path):
    archive_digest = protocol.digest(archive_path)
    if archive_digest != PACKAGE_SHA:
        raise ValueError("prepared archive SHA-256 differs from the frozen private dataset version")
    with zipfile.ZipFile(archive_path) as z:
        items = {name: z.read(f"dataset/{name}") for name in ("manifest.json", "train.parquet", "validation.parquet", "test.parquet")}
    for name, raw in items.items():
        if hashlib.sha256(raw).hexdigest() != protocol.PINS[name]:
            raise ValueError(f"split member SHA-256 mismatch: {name}")
    meta = json.loads(items["manifest.json"])
    if meta["dataset_hash"] != protocol.DATA_HASH or meta["feature_columns"][:len(protocol.FEATURE_COLS)] != protocol.FEATURE_COLS:
        raise ValueError("prepared archive dataset or feature schema mismatch")
    result = {}
    for split, expected in protocol.EXPECTED.items():
        frame = pl.read_parquet(BytesIO(items[f"{split}.parquet"]), columns=[*protocol.METADATA, *protocol.FEATURE_COLS])
        if (frame.height, frame["label"].sum()) != expected:
            raise ValueError(f"row balance mismatch: {split}")
        if frame["event_id"].n_unique() != frame.height or not frame.select(protocol.KEYS).equals(frame.sort(["timestamp", "event_id"]).select(protocol.KEYS)):
            raise ValueError(f"row key/order mismatch: {split}")
        if result and list(result.values())[-1]["timestamp"].max() >= frame["timestamp"].min():
            raise ValueError("split chronology mismatch")
        if not frame.select(pl.all_horizontal(pl.col(protocol.FEATURE_COLS).is_finite().fill_null(False)).all()).item():
            raise ValueError(f"nonfinite model input: {split}")
        result[split] = frame
    return result


def frozen_selection(frames):
    keys = pl.read_parquet(SOURCE_DIR / "panel_selection.parquet")
    members = frames["test"][protocol.panel_indices(frames["test"]["label"], 1000, 42)]
    if not keys.equals(members.select(protocol.METADATA)):
        raise ValueError("locked sample membership differs")
    roster = json.loads((SOURCE_DIR / "queue_keys.json").read_text())
    groups = []
    for split, count in (("validation", 100), ("test", 152)):
        left = pl.DataFrame(roster[split], schema=protocol.KEYS, orient="row")
        f = left.join(frames[split], on=protocol.KEYS, validate="1:1", maintain_order="left")
        if f.height != count or not f.select(protocol.KEYS).equals(left):
            raise ValueError(f"frozen XGB queue mismatch: {split}")
        groups.append(f.with_columns(pl.lit(split).alias("split")))
    return members, pl.concat(groups)


class Scorer:
    def __init__(self, workspace):
        if not torch.cuda.is_available():
            raise RuntimeError("CUDA GPU required")
        native = torch.cuda.is_bf16_supported(including_emulation=False)
        if not native and os.environ.get("KEV_ALLOW_FP16") != "1":
            raise RuntimeError("native BF16 CUDA GPU required; no automatic change to precision")
        base, release = workspace / "base", workspace / "release"
        pilot.verify_pinned_files(release, base)
        protocol.verify(SOURCE_DIR / "tuned_pointer_head.safetensors")
        ck = pilot.Checkpoint(str(release))
        if ck.meta.base != "Qwen/Qwen3.5-0.8B-Base" or ck.meta.base_revision != pilot.BASE:
            raise ValueError("pinned base identity differs from released head")
        ck.meta.base, ck.meta.base_revision = str(base), None
        self.checkpoint = ck
        self.tuned_state = load_file(SOURCE_DIR / "tuned_pointer_head.safetensors", device="cpu")
        self.tok, self.model = ck.load("cuda" if native else "cpu", pilot.LoadOptions(dtype=torch.bfloat16, merge=True, backend="torch", attn="sdpa"))
        self.model.requires_grad_(False).eval()
        self.tuned = self.tuned_head(self.model)
        self.dtype = "bfloat16" if native else None

    def tuned_head(self, model):
        head = copy.deepcopy(model.head)
        head.load_state_dict(self.tuned_state)
        head.eval().requires_grad_(False)
        head.temperature = 1.0
        return head

    def verify_device_route(self, train_features):
        if self.dtype == "bfloat16":
            return {"status": "native", "dtype": self.dtype}
        sample_idx = np.sort(np.random.Generator(np.random.PCG64(191)).choice(train_features.height, 96, replace=False))
        encoded = self.encode(train_features[sample_idx])
        ref_model, ref_tuned = self.model, self.tuned
        print("T4: testing against frozen batch=1 CPU BF16 checkpoint on training features only", flush=True)
        reference = self.canonical_probe(encoded)
        if not np.isfinite(reference).all():
            raise ValueError("nonfinite CPU BF16 reference")
        runs = []
        for dtype in (torch.float16, torch.float32):
            name = str(dtype).replace("torch.", "")
            try:
                self.model = copy.deepcopy(ref_model)
                self.model.lm.to(device="cuda", dtype=dtype)
                self.model.head.to(device="cuda", dtype=torch.float32)
                self.model.device = "cuda"
                self.tuned = self.tuned_head(self.model)
                result = self.score(encoded, 1)
                maxdiff = np.max(np.abs(reference-result), axis=0).tolist()
                rho = [float(spearmanr(a, b).statistic) for a, b in zip(reference.T, result.T, strict=True)]
                good = max(maxdiff) <= 0.035 and all(np.isfinite(x) and x >= 0.98 for x in rho)
                runs.append({"dtype": name, "eligible": bool(good), "head_probability_max_abs": maxdiff,
                             "head_spearman": [x if np.isfinite(x) else None for x in rho]})
            except (RuntimeError, ValueError) as exc:
                good = False
                runs.append({"dtype": name, "eligible": False, "error": f"{type(exc).__name__}: {str(exc)[:300]}"})
            print(json.dumps(runs[-1]), flush=True)
            if good:
                self.dtype = name
                return {"status": "passed", "dtype": name, "reference": "CPU BF16 merged release, batch=1", "probe_training_rows": len(encoded), "routes": runs}
            self.model, self.tuned = ref_model, ref_tuned
            torch.cuda.empty_cache()
        raise RuntimeError("No permitted T4 precision passed training-only CPU BF16 agreement; " + json.dumps(runs))

    def encode(self, feature_only):
        if feature_only.columns != protocol.FEATURE_COLS:
            raise ValueError("feature-only scoring boundary violated")
        enc = []
        for row in feature_only.iter_rows(named=True):
            req = pilot.SystemOneRequest.model_validate(protocol.request_from_row(row))
            rec, metadata = pilot.to_record(req)
            if metadata[0]["keys"] != ["false", "true"]:
                raise ValueError("invalid option order")
            state, pos, (branch,) = pilot.rows_of(self.model.encode(self.tok, rec, strict=True))
            enc.append(((state + branch["ids"], pos + branch["pos"]), len(state) + branch["decide"], [len(state) + i for i in branch["opts"]]))
        return enc

    @torch.inference_mode()
    def score(self, encoded, batch):
        scores = []
        for offset in range(0, len(encoded), batch):
            q = encoded[offset:offset + batch]
            h = self.model._rows_hidden([r[0] for r in q])
            d = torch.stack([t[row[1]] for t, row in zip(h, q, strict=True)])
            o = torch.stack([t[row[2]] for t, row in zip(h, q, strict=True)])
            p = torch.stack([pilot.logits(head, d, o).softmax(-1)[:, 1] for head in (self.model.head, self.tuned)], dim=-1)
            if not torch.isfinite(p).all():
                raise ValueError("nonfinite predictions")
            scores.append(p.cpu().numpy())
        return np.concatenate(scores, axis=0)

    @torch.inference_mode()
    def canonical_probe(self, encoded):
        scores = []
        for row in encoded:
            tokens, d, o = row
            (h,) = self.model._rows_hidden([tokens])
            scores.append([float(head(h[d], h[o]).softmax(-1)[1]) for head in (self.model.head, self.tuned)])
        return np.asarray(scores)


def benchmark(scorer, train_features):
    idx = np.sort(np.random.Generator(np.random.PCG64(83)).choice(train_features.height, 192, replace=False))
    samples = scorer.encode(train_features[idx])
    scorer.score(samples[:3], 1)
    start = time.monotonic()
    canonical = scorer.canonical_probe(samples)
    elapsed = time.monotonic() - start
    one = scorer.score(samples, 1)
    parity = float(np.max(np.abs(canonical - one)))
    if parity > 0.005:
        raise ValueError(f"single-row cloud readout does not match canonical same-device path: {parity}")
    report = [{"batch": 1, "seconds": elapsed, "eligible": True, "canonical_probability_max_abs": parity}]
    for batch in TESTRUN_BATCHES:
        try:
            start = time.monotonic()
            result = scorer.score(samples, batch)
            elapsed = time.monotonic() - start
        except torch.cuda.OutOfMemoryError:
            torch.cuda.empty_cache()
            report.append({"batch": batch, "eligible": False, "reason": "CUDA OOM"})
            continue
        diff = np.abs(one - result).max(axis=0).tolist()
        rho = [float(spearmanr(a, b).statistic) for a, b in zip(one.T, result.T, strict=True)]
        ok = max(diff) <= 0.025 and all(np.isfinite(x) and x >= 0.98 for x in rho)
        report.append({"batch": batch, "seconds": elapsed, "eligible": bool(ok), "head_probability_max_abs": diff,
                       "head_spearman": [x if np.isfinite(x) else None for x in rho]})
    return min((row for row in report if row["eligible"]), key=lambda row: row["seconds"])["batch"], report


def predictions(scorer, raw, batch):
    cols = [*(["split"] if "split" in raw.columns else []), *protocol.METADATA]
    values = scorer.score(scorer.encode(raw.select(protocol.FEATURE_COLS)), batch)
    return raw.select(cols).with_columns(pl.Series("released_score", values[:, 0], dtype=pl.Float64),
                                         pl.Series("tuned_score", values[:, 1], dtype=pl.Float64))


def commit_part(df, path, info):
    if path.exists() or path.with_suffix(".json").exists():
        raise FileExistsError(path)
    tmp = path.with_suffix(".partial")
    if tmp.exists():
        raise FileExistsError(tmp)
    df.write_parquet(tmp)
    tmp.rename(path)
    protocol.dump_new(path.with_suffix(".json"), {**info, "count": df.height, "sha256": protocol.digest(path)})


def read_part(path, raw, info):
    r = json.loads(path.with_suffix(".json").read_text())
    if any(r.get(k) != v for k, v in info.items()) or r["sha256"] != protocol.digest(path):
        raise ValueError(f"incompatible resume part: {path}")
    f = pl.read_parquet(path)
    if not f.select(protocol.METADATA).equals(raw.select(protocol.METADATA)) or r["count"] != f.height:
        raise ValueError("resumed predictions do not match requested rows")
    for col in ("released_score", "tuned_score"):
        x = f[col].to_numpy()
        if not np.isfinite(x).all() or np.min(x) < 0 or np.max(x) > 1:
            raise ValueError("invalid resumed probabilities")
    return f


def threshold_metrics(validation, test, col):
    target = len(validation) * BUDGET // 1_000_000
    vals = validation[col].to_numpy()
    cutoff = float(np.partition(vals, len(vals) - target)[-target])
    inclusive = int(np.count_nonzero(vals >= cutoff)) <= target
    test_score = test[col].to_numpy()
    alerts = test_score >= cutoff if inclusive else test_score > cutoff
    y = test["label"].to_numpy()
    tp = int(np.sum(alerts & (y == 1)))
    fp = int(np.sum(alerts & (y == 0)))
    p, r = tp / (tp + fp) if tp + fp else 0.0, tp / int(y.sum())
    return {"average_precision": average_precision_score(y, test_score), "validation_target_alerts": target,
            "threshold": cutoff, "inclusive": inclusive, "validation_alerts": int(np.count_nonzero(vals >= cutoff if inclusive else vals > cutoff)),
            "matched_alerts": tp, "unmatched_alerts": fp, "precision": p, "recall": r, "f1": 2*p*r/(p+r) if p+r else 0.0,
            "unmatched_alerts_per_million_unmatched": fp * 1_000_000 / int((y == 0).sum())}


def main(input_root, workspace, output, seconds, resume=None):
    started = time.monotonic()
    output.mkdir(parents=True, exist_ok=False)
    identity = {"scope": "exact prepared retrospective LANL benchmark, not whole raw dataset or calibrated attack probability",
                "dataset_hash": protocol.DATA_HASH, "private_input_archive_sha256": PACKAGE_SHA,
                "input_member_sha256": {x: protocol.PINS[x] for x in ("manifest.json", "train.parquet", "validation.parquet", "test.parquet")},
                "pinned_base": pilot.BASE, "pinned_adapter": pilot.RELEASE, "pinned_code": pilot.SOURCE,
                "head_sha256": protocol.PINS["tuned_pointer_head.safetensors"],
                "cloud_source_sha256": protocol.digest(Path(__file__)), "cloud_protocol_sha256": protocol.digest(SOURCE_DIR / "cloud_protocol.md"),
                "local_replay_source_sha256": protocol.digest(SOURCE_DIR / "run_replay.py"),
                "gpu": torch.cuda.get_device_name() if torch.cuda.is_available() else None,
                "capability": torch.cuda.get_device_capability() if torch.cuda.is_available() else None,
                "python": platform.python_version(), "torch": torch.__version__,
                "transformers": pilot.transformers.__version__, "numpy": np.__version__, "polars": pl.__version__}
    identity["capability"] = list(identity["capability"]) if identity["capability"] else None
    protocol.dump_new(output / "runtime.json", identity)
    frames = read_archive(available_package(input_root))
    panel, queue = frozen_selection(frames)
    scorer = Scorer(workspace)
    train_features = frames.pop("train").select(protocol.FEATURE_COLS)
    route = scorer.verify_device_route(train_features)
    protocol.dump_new(output / "precision_parity.json", route)
    identity["model_dtype"] = scorer.dtype
    identity["precision_check_sha256"] = protocol.digest(output / "precision_parity.json")
    protocol.dump_new(output / "execution.json", identity)
    for arm, f in (("panel", panel), ("queue", queue)):
        print(f"Scoring {arm}: {f.height} rows with frozen heads", flush=True)
        before = time.monotonic()
        pred = predictions(scorer, f, 1)
        target = output / arm
        target.mkdir()
        info = {**identity, "arm": arm, "batch": 1, "seconds": time.monotonic()-before}
        if arm == "panel":
            info["sampled_panel_nonweighted_ap_only"] = {c: average_precision_score(pred["label"], pred[c]) for c in ("released_score", "tuned_score")}
        commit_part(pred, target / "predictions.parquet", info)
        print(f"Committed {arm} predictions", flush=True)

    if resume:
        prior = json.loads((resume / "training_parity.json").read_text())
        prior_identity = json.loads((resume / "execution.json").read_text())
        if {k:v for k,v in identity.items() if k != "precision_check_sha256"} != {k:v for k,v in prior_identity.items() if k != "precision_check_sha256"}:
            raise ValueError("resume execution identity differs")
        batch, compare = prior["chosen_batch"], prior["candidate_measurements"]
    else:
        batch, compare = benchmark(scorer, train_features)
    protocol.dump_new(output / "training_parity.json", {"chosen_batch": batch, "candidate_measurements": compare})
    resume_identity = {k:v for k,v in identity.items() if k != "precision_check_sha256"}
    fingerprint = hashlib.sha256(json.dumps({**resume_identity, "chunk": CHUNK, "feature_batch": batch}, sort_keys=True).encode()).hexdigest()
    print(f"Train-only parity gate: geometry batch={batch}; start full split replay", flush=True)
    done = {}
    for split, raw in frames.items():
        dest = output / split
        dest.mkdir()
        done[split] = 0
        for offset in range(0, raw.height, CHUNK):
            if time.monotonic() - started >= seconds:
                protocol.dump_new(output / "completion.json", {"status": "partial", "rows": done, "fingerprint": fingerprint})
                print(f"Graceful time boundary; verified rows={done}", flush=True)
                return
            block = raw.slice(offset, CHUNK)
            name = f"part-{offset:06d}.parquet"
            info = {"fingerprint": fingerprint, "split": split, "offset": offset, "batch": batch}
            source = resume / split / name if resume else None
            pred = read_part(source, block, info) if source is not None and source.exists() else predictions(scorer, block, batch)
            commit_part(pred, dest / name, info)
            done[split] += block.height
            print(f"{split}: {done[split]}/{raw.height} verified predictions", flush=True)

    results = {s: pl.concat([read_part(output / s / f"part-{o:06d}.parquet", raw.slice(o, CHUNK),
                                     {"fingerprint": fingerprint, "split": s, "offset": o, "batch": batch})
                             for o in range(0, raw.height, CHUNK)]) for s, raw in frames.items()}
    metrics = {c: threshold_metrics(results["validation"], results["test"], c) for c in ("released_score", "tuned_score")}
    protocol.dump_new(output / "completion.json", {"status": "complete", "rows": done, "fingerprint": fingerprint,
                      "elapsed_seconds": time.monotonic()-started, "test_metrics": metrics})
    print(json.dumps(metrics), flush=True)


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("--input-root", type=Path, required=True)
    a.add_argument("--workspace", type=Path, required=True)
    a.add_argument("--output", type=Path, required=True)
    a.add_argument("--resume", type=Path)
    a.add_argument("--max-seconds", type=int, default=6900)
    args = a.parse_args()
    main(args.input_root, args.workspace, args.output, args.max_seconds, args.resume)
