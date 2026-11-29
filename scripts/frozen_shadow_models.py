"""Freeze/reload the LANL controls for cross-dataset ranking. No target fitting."""
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import polars as pl
from scipy.special import expit
import torch
from threadpoolctl import threadpool_limits
from xgboost import XGBClassifier

from results_final_delivery.supervised_temporal_shadow import study
from results_final_delivery.supervised_temporal_shadow import network as net

ROOT = Path(__file__).resolve().parents[1]
TRIAL = ROOT / "results_final_delivery/supervised_temporal_shadow_v1"
CONTROLS = ROOT / "results_final_delivery/supervised_temporal_controls_v1"
SOURCE_RECEIPT = "0bebe3c8938ca46a3dfb962da0fbb1ee8e8b881686108b676bee57bfcdb099cc"


def ranks(values):
    # Competition ranks: equal AP gets the same rank.
    return {k: None if v is None else 1 + sum(w is not None and w > v for w in values.values())
            for k, v in values.items()}


def decisions(score, cutoff, how):
    if how not in ("strict", "inclusive"):
        raise ValueError("Unknown alert threshold semantics")
    return score >= cutoff if how == "inclusive" else score > cutoff


def check_parity(previous, replay, cutoff, how):
    if (previous.shape != replay.shape or not np.allclose(previous, replay, rtol=0., atol=2e-7)
            or not np.array_equal(decisions(previous, cutoff, how), decisions(replay, cutoff, how))):
        raise ValueError("Original LANL validation scores or flags not reproduced")


def checked_source():
    f = TRIAL / "receipt.json"
    if net.sha(f) != SOURCE_RECEIPT:
        raise ValueError("The original training receipt changed")
    d = json.loads(f.read_bytes())
    if any(net.sha(TRIAL / n) != d["files"][n] for n in (
        "model/weights.npz", "model/model.json", "rules.json", "lanl_validation.parquet"
    )) or any(net.sha(Path(study.__file__).parent / n) != v for n, v in d["source_sha256"].items()):
        raise ValueError("Frozen weights, scoring rules or training code changed")
    return json.loads((TRIAL / "rules.json").read_bytes())


def score_frame(frame, bundle_dir=CONTROLS):
    """Return (score, flag) dictionaries; cold site, sorted observations, no labels."""
    bundle_dir = Path(bundle_dir)
    rule = checked_source()
    meta = json.loads((bundle_dir / "receipt.json").read_bytes())
    if meta["original_study_sha256"] != SOURCE_RECEIPT or any(
        net.sha(bundle_dir / k) != v for k, v in meta["files"].items()
    ):
        raise ValueError("Frozen control identity changed")
    detector = net.load_detector(TRIAL/"model")
    off = net.TemporalNet(detector.vocab.width, False)
    with np.load(bundle_dir/"off.npz", allow_pickle=False) as p:
        off.load_state_dict({k: torch.from_numpy(p[k]) for k in off.state_dict()})
    enc = net.encode(frame, detector.vocab)
    ids = np.arange(len(enc.time))
    out = {"graph": net.predict(detector.net, enc, ids), "neural_no_graph": net.predict(off, enc, ids)}
    with np.load(bundle_dir/"lr.npz", allow_pickle=False) as p:
        out["logistic"] = expit(enc.current @ p["coef"].ravel() + float(p["bias"][0]))
    for k in ("xgb_current", "xgb_history"):
        estimator = XGBClassifier()
        estimator.load_model(bundle_dir / (k + ".ubj"))
        estimator.set_params(n_jobs=2)
        out[k] = estimator.predict_proba(study.tree_inputs(enc, ids, k=="xgb_history"))[:, 1].astype(float)
    return out, {k: decisions(v, rule[k]["threshold"], rule[k]["threshold_semantics"]) for k,v in out.items()}


def freeze():
    if CONTROLS.exists():
        raise FileExistsError(CONTROLS)
    rules = checked_source()
    if net.sha(study.PACKAGE) != study.PACKAGE_SHA:
        raise ValueError("Unrecognized LANL archive")
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    with ZipFile(study.PACKAGE) as z, threadpool_limits(2):
        def read(part):
            return study.checked_partition(z.read("dataset/"+part+".parquet"), study.LANL_SHA[part], labeled=True)
        tr, val = read("train"), read("validation")
        voc = net.Vocabulary.fit(tr)
        models, _, _ = study.fit(net.encode(tr, voc), tr["label"].to_numpy())
        CONTROLS.mkdir(exist_ok=False)
        np.savez(CONTROLS/"off.npz", **{k:v.numpy() for k,v in models["neural_no_graph"].state_dict().items()})
        np.savez(CONTROLS/"lr.npz", coef=models["logistic"].coef_, bias=models["logistic"].intercept_)
        for arm in ("xgb_current","xgb_history"):
            models[arm].save_model(CONTROLS/(arm+".ubj"))
        payload = {"original_study_sha256": SOURCE_RECEIPT, "files": {
            p.name:net.sha(p) for p in sorted(CONTROLS.iterdir())}, "validation_rows":len(val)}
        # Validate serialized models, not just the in-memory estimators.
        (CONTROLS/"receipt.json").write_text(json.dumps(payload, sort_keys=True,indent=2),encoding="utf-8")
        try:
            scores, _ = score_frame(study.stack_frames(tr,val))
            prior = pl.read_parquet(TRIAL/"lanl_validation.parquet")
            if not prior.select("event_id","timestamp","label").equals(val.select("event_id","timestamp","label")):
                raise ValueError("Validation row mapping changed")
            for arm,s in scores.items():
                check_parity(prior[arm].to_numpy(),s[len(tr):],rules[arm]["threshold"],rules[arm]["threshold_semantics"])
        except Exception:
            # Retain diagnostics but never expose an unverified bundle as usable.
            (CONTROLS/"receipt.json").rename(CONTROLS/"failed-parity.json")
            raise
        print("Serialized graph and four frozen controls reproduced all validation scores and flags.",flush=True)


if __name__ == "__main__":
    freeze()
