"""One frozen, supervised temporal-graph fit and two retrospective evaluations.

Run once: python -m results_final_delivery.supervised_temporal_shadow.study
Use --out NEW_DIRECTORY for an independent rerun. Does not use the case journal.
"""
from __future__ import annotations

import argparse
import io
import json
import platform
import zipfile
from dataclasses import asdict
from pathlib import Path

import numpy as np
import polars as pl
import sklearn
import torch
import xgboost
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from threadpoolctl import threadpool_limits
from xgboost import XGBClassifier

from latmove_tgn.evaluation.thresholds import apply_alert_threshold, select_threshold_for_alert_budget
from .network import (FIELDS, K, TemporalNet, Vocabulary, encode, freeze_detector, load_detector,
                      predict, raw, score_events, sha, tensors)

ROOT = Path(__file__).resolve().parents[2]
PLAN = ROOT / "docs/superpowers/plans/2026-11-25-supervised-temporal-shadow.md"
PLAN_SHA = "44b285d39323af79800653e133cac239c4d54d6b98ecf84acd6821e5897afea9"
PACKAGE = ROOT / "artifacts/portable/flow-20261115-v3/dataset/portable-flow-inputs.bin"
PACKAGE_SHA = "7ff3e790787144889eb1e8e291fed4ee525e24c04dfc4be9f0fdc7fb84300f08"
SYNTH = ROOT / "results_final_delivery/cloud/raw/prep/synthetic-auth"
DEFAULT = ROOT / "results_final_delivery/supervised_temporal_shadow_v1"
LANL_SHA = dict(train="c91ef36b9c0f95b6c3bf572ade49680b128c795da72fa617f266092c321d4c88",
                 validation="5d43aeb0c0d662801f90f0c47612faae3b0a638e30a2225cd7d893078354df7c",
                 test="644cf132276de2179da515ea50f0e4dd4cae530d8cc042c76aec47878ad88132")
SYN_SHA = dict(train="bf7c7120565eb570e996a31b02c99c7bf82044161288fb59b05ac223e45cb00d",
               validation="92eae08b6d8bb10b48e97a01de7e81039f6c897f4795a7723b8588e127c0355a",
               test="fea7b88340dd7605fe524139d3deb649137ce8bf43a950f0c3e4bc3f1e81481e")
ARMS = ("graph", "neural_no_graph", "logistic", "xgb_current", "xgb_history")
XGB = dict(n_estimators=200, max_depth=4, learning_rate=.05, tree_method="hist",
           eval_metric="logloss", random_state=42, n_jobs=2)
SEED, EPOCHS, BATCH = 42, 8, 512


def checked_partition(path_or_bytes, expected, *, labeled):
    import hashlib
    in_memory = isinstance(path_or_bytes, bytes)
    digest = hashlib.sha256(path_or_bytes).hexdigest() if in_memory else sha(path_or_bytes)
    if digest != expected:
        raise ValueError("Prepared source digest differs")
    data = io.BytesIO(path_or_bytes) if in_memory else path_or_bytes
    fields = ["event_id", *FIELDS] + (["label"] if labeled else [])
    if not set(fields) <= set(pl.read_parquet_schema(data)):
        raise ValueError("Missing required event or label fields")
    if in_memory:
        data.seek(0)
    frame = pl.read_parquet(data, columns=fields).sort("timestamp", "event_id")
    raw(frame)
    if frame["event_id"].n_unique()!=frame.height or frame["event_id"].null_count():
        raise ValueError("Missing/duplicate event identity")
    if labeled and (frame["label"].null_count() or not set(frame["label"].unique()) <= {0, 1}):
        raise ValueError("Invalid reference labels")
    return frame


def ensure_after(earlier, later):
    if (earlier["timestamp"][-1] >= later["timestamp"][0]
            or np.intersect1d(earlier["event_id"].to_numpy(), later["event_id"].to_numpy()).size):
        raise ValueError("Partition time or identity overlap")


def tree_inputs(enc, ids, history):
    """Summary control: current event plus sum/K of the same masked prior raw messages per endpoint."""
    ids = np.asarray(ids)
    if not history:
        return enc.current[ids]
    parts = []
    for i in range(0, len(ids), 2048):
        x, msg, mask = enc.gather(ids[i:i+2048])
        parts.append(np.concatenate([x, (msg.sum(2)/K).reshape(len(x), -1), mask.mean(2).astype(np.float32)], axis=1))
    return np.concatenate(parts)


def fit(enc, y):
    if set(np.unique(y))!={0, 1}:
        raise ValueError("Both labels required in training")
    w = float(np.sqrt(np.count_nonzero(y==0) / np.count_nonzero(y==1)))
    models, losses = {}, {}
    for arm in ARMS[:2]:
        torch.manual_seed(SEED)
        net = TemporalNet(enc.current.shape[1], arm=="graph")
        opt = torch.optim.AdamW(net.parameters(), lr=.001, weight_decay=.01)
        bce = torch.nn.BCEWithLogitsLoss(pos_weight=torch.tensor(w))
        rng = np.random.default_rng(SEED)
        labels = torch.tensor(y, dtype=torch.float32)
        losses[arm] = []
        for epoch in range(EPOCHS):
            order = rng.permutation(len(y))
            total = 0.
            for i in range(0, len(y), BATCH):
                ids = order[i:i+BATCH]
                opt.zero_grad()
                loss = bce(net(*tensors(enc, ids)), labels[ids])
                loss.backward()
                opt.step()
                total += float(loss.detach())*len(ids)
            losses[arm].append(total/len(y))
            print(arm, "epoch", epoch+1, "train loss", total/len(y), flush=True)
        models[arm] = net.eval()
    ids = np.arange(len(y))
    for arm in ARMS[2:]:
        est = (LogisticRegression(C=1, max_iter=2000, tol=1e-8, solver="lbfgs", random_state=SEED)
               if arm=="logistic" else XGBClassifier(**XGB))
        est.fit(tree_inputs(enc, ids, arm=="xgb_history"), y)
        models[arm] = est
    return models, w, losses


def score(models, enc, ids):
    result = {}
    for arm, model in models.items():
        result[arm] = (predict(model, enc, ids) if arm in ARMS[:2] else
                       model.predict_proba(tree_inputs(enc, ids, arm=="xgb_history"))[:, 1].astype(np.float64))
    return result


def budget_rule(scores):
    return select_threshold_for_alert_budget(np.asarray(scores), 1000)


def metrics(y, scores, rule):
    y = np.asarray(y)==1
    flags = apply_alert_threshold(np.asarray(scores), rule)
    n, a, p, tp = len(y), int(flags.sum()), int(y.sum()), int((flags & y).sum())
    return dict(events=n, positives=p, prevalence=p/n,
                average_precision=float(average_precision_score(y, scores)) if p else None,
                matches=tp, misses=p-tp, unmatched=a-tp, alerts=a,
                precision=tp/a if a else 0., recall=tp/p if p else None,
                f1=2*tp/(a+p) if a+p else 0.,
                unmatched_per_million_negatives=(a-tp)*1e6/(n-p) if n>p else None, queue_per_million=a*1e6/n)


def export(out, name, frame, scores, rules, rows, daily):
    pred = frame.select("event_id", "timestamp", "label").with_columns([pl.Series(k, scores[k]) for k in ARMS])
    pred.write_parquet(out / (name+".parquet"))
    y, days = frame["label"].to_numpy(), frame["timestamp"].to_numpy()//86400
    for arm in ARMS:
        rows.append(dict(cohort=name, arm=arm, **metrics(y, scores[arm], rules[arm])))
        for day in np.unique(days):
            mask = days==day
            daily.append(dict(cohort=name, arm=arm, day=int(day), **metrics(y[mask], scores[arm][mask], rules[arm])))


def write_json(path, obj):
    path.write_text(json.dumps(obj, indent=2, allow_nan=False)+"\n", encoding="utf-8")


def stack_frames(*frames):
    return pl.concat([f.select(FIELDS) for f in frames], how="vertical_relaxed")


def run(out):
    out = Path(out)
    if out.exists():
        raise FileExistsError("Output already exists; choose a new directory")
    if sha(PLAN) != PLAN_SHA or sha(PACKAGE)!=PACKAGE_SHA:
        raise ValueError("Frozen protocol or LANL archive differs")
    out.mkdir(parents=True)
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    with threadpool_limits(2), zipfile.ZipFile(PACKAGE) as z:
        def lanl(part):
            return checked_partition(z.read("dataset/"+part+".parquet"), LANL_SHA[part], labeled=True)
        train = lanl("train")
        vocab = Vocabulary.fit(train)
        train_enc = encode(train, vocab)
        models, weight, losses = fit(train_enc, train["label"].to_numpy())
        del train_enc
        val = lanl("validation")
        ensure_after(train, val)
        context = stack_frames(train, val)
        val_scores = score(models, encode(context, vocab), np.arange(train.height,context.height))
        rules = {arm: budget_rule(val_scores[arm]) for arm in ARMS}
        write_json(out/"rules.json", {k: asdict(v) for k,v in rules.items()})
        rule = rules["graph"]
        freeze_detector(out/"model", models["graph"], vocab, rule.threshold, rule.threshold_semantics)
        restored = load_detector(out/"model")
        print("Frozen bundle written", flush=True)
        rows, daily = [], []
        export(out, "lanl_validation", val, val_scores, rules, rows, daily)
        test = lanl("test")
        ensure_after(train,test)
        ensure_after(val,test)
        encoded = encode(stack_frames(train,val,test), vocab)
        test_ids = np.arange(context.height, len(encoded.time))
        test_scores = score(models, encoded, test_ids)
        del encoded
        # Half-open cut at a whole timestamp; warm state includes all train/validation
        # observations and no reference labels. Check actual detector on independent replay.
        end = int(np.searchsorted(test["timestamp"].to_numpy(), test["timestamp"][511], side="right"))
        checked, flags = score_events(restored, test[:end], warmup=context)
        if not np.allclose(test_scores["graph"][:end],checked,rtol=0,atol=2e-7) or not np.array_equal(
                apply_alert_threshold(test_scores["graph"][:end], rule),flags):
            raise ValueError("Portable checkpoint and scored study differ")
        export(out, "lanl_test", test, test_scores, rules, rows, daily)
        del test_scores, context
        def synth(part):
            return checked_partition(SYNTH/(part+".parquet"), SYN_SHA[part], labeled=part=="test")
        warm1, warm2, target = (synth(k) for k in ("train","validation","test"))
        ensure_after(warm1,warm2); ensure_after(warm1,target); ensure_after(warm2,target)
        external = encode(stack_frames(warm1,warm2,target), vocab)
        external_scores = score(models, external, np.arange(len(warm1)+len(warm2),len(external.time)))
        export(out, "synthetic_transfer", target, external_scores, rules, rows, daily)
    pl.DataFrame(rows).write_csv(out/"comparison.csv")
    pl.DataFrame(daily, infer_schema_length=None).write_csv(out/"daily.csv")
    contrasts = []
    for cohort in ("lanl_test","synthetic_transfer"):
        by_arm = {r["arm"]:r["average_precision"] for r in rows if r["cohort"]==cohort}
        best = max(ARMS[1:], key=by_arm.get)
        contrasts.append(dict(cohort=cohort, graph_minus_no_graph=by_arm["graph"]-by_arm["neural_no_graph"],
                              strongest_measured_baseline=best, graph_minus_best=by_arm["graph"]-by_arm[best]))
    write_json(out/"contrasts.json", contrasts)
    write_json(out/"receipt.json", dict(format="supervised-temporal-shadow-study-v1", plan_sha256=PLAN_SHA,
        source_sha256={name:sha(Path(__file__).parent/name) for name in ["network.py","study.py"]},
        inputs={"portable_lanl_sha256":PACKAGE_SHA, "lanl_partitions":LANL_SHA, "synthetic_partitions":SYN_SHA},
        model_protocol=dict(seed=SEED,epochs=EPOCHS,batch=BATCH,hidden=32,history_slots=K,optimizer="AdamW",
            lr=.001,weight_decay=.01,pos_weight=weight,train_loss=losses,torch_threads=2,
            logistic="current one-hot metadata and self loop; C=1 lbfgs unweighted; no continuous learned scaling",
            xgb=XGB, xgb_history="current + per-endpoint sum/K of same signed, timed, one-hot messages and slot availability",
            neural_control="same topology/seed/schedule as graph, endpoint message pools fixed at zero"),
        implementation={"python":platform.python_version(),"torch":torch.__version__,"numpy":np.__version__,
                        "polars":pl.__version__,"sklearn":sklearn.__version__,"xgboost":xgboost.__version__},
        protocol="Train only original LANL train; frozen LANL validation threshold at 1000/M with ties unsplit. Synthetic train and validation are unlabelled warm-up only, after independent cold reset.",
        archive_limits="Previously examined; label-dependent retention strongly enriches LANL history. Not deployment performance. Independent simulation is not an incident source. No queue promotion.",
        train_rows=train.height,train_positives=int(train["label"].sum()),warmup_synthetic_rows=len(warm1)+len(warm2),
        parity={"lanl_test_rows_checked":end, "scores_abs_tolerance":2e-7, "all_flags_identical":True},
        files={p.relative_to(out).as_posix():sha(p) for p in sorted(out.rglob("*")) if p.is_file()}))
    return out


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,default=DEFAULT)
    print(run(parser.parse_args().out))
