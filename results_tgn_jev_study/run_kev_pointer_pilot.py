"""Local-only comparison of the released Kev head and a supervised head-only fit."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
import time

import torch
import torch.nn.functional as F
import transformers
import peft
import accelerate
from kev.api import SystemOneRequest, to_record
from kev.checkpoint import Checkpoint, LoadOptions
from kev.model import rows_of
from safetensors.torch import save_file
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score


RELEASE = "bf75a6a8848ea6960ff2ed108d9ed44c2941174f"
BASE = "dc7cdfe2ee4154fa7e30f5b51ca41bfa40174e68"
SOURCE = "6b719c3c3f367295f6ef336f4f751cf5ff970abc"
QUESTION = "published_annotation"
SEED, EPOCHS, LR, TRAIN_BATCH = 42, 8, 1e-4, 16
BASE_WEIGHTS_NAME = "model.safetensors-00001-of-00001.safetensors"
BASE_WEIGHTS_BYTES = 1746942600
PINNED_FILES = {
    "adapter_config.json": "748acb2cda88454cb1ba69d745ba336f3fcb5486eac349e90960c8b8d8d3e854",
    "adapter_model.safetensors": "9b908623acb162118575f4e7a94524f9c139c335be4bfb74d6cfceca01e1885a",
    "head.pt": "f400bd12802b2b105ae45d6b03774a158a3db4fccff42413734ddca2e5c920b6",
    "config.json": "b90b86f35c8e6925ef74ee04d0e758f0a845c83a42089ad82bbaa948de9b4204",
    BASE_WEIGHTS_NAME: "c2b1e5a17d9c1e27685d92ed9b382911ebb99955ecd89052d1721241adfbab6c",
    "model.safetensors.index.json": "ce9a885efdf27d3664fdef5d512ad365216f1074051ef840c7cd8e5431495d0a",
    "tokenizer.json": "fe000e3ed39ed12b8d2481d527d44f93c65d37e87645d2dcc80d1bf9d50d2927",
    "tokenizer_config.json": "e611fbccc7c29ef3b1cafb1cb7ea548d189968632901d678fd62be68c47885de",
}


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify_pinned_files(adapter, base):
    for name, expected in PINNED_FILES.items():
        root = adapter if name.startswith(("adapter_", "head.")) else base
        if digest(root / name) != expected:
            raise ValueError(f"pinned SHA256 mismatch: {root / name}")


def wait_for_base(base, seconds):
    file = base / BASE_WEIGHTS_NAME
    deadline = time.monotonic() + seconds
    last_progress = time.monotonic()
    seen = -1
    while True:
        count = file.stat().st_size if file.exists() else 0
        if count == BASE_WEIGHTS_BYTES:
            return
        now = time.monotonic()
        if now >= deadline or count > BASE_WEIGHTS_BYTES or now - last_progress >= 300:
            raise RuntimeError(f"pinned base download did not complete: {count}/{BASE_WEIGHTS_BYTES} bytes")
        if count != seen:
            print(f"pinned base download: {count}/{BASE_WEIGHTS_BYTES} bytes", flush=True)
            seen, last_progress = count, now
        time.sleep(15)


def read_split(source, name, receipt):
    path = source / f"{name}.jsonl"
    if digest(path) != receipt["sha256"][path.name]:
        raise ValueError(f"unexpected input contents: {path}")
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        raw = json.loads(line)
        q = raw["questions"][QUESTION]
        label = q["label"]
        if type(label) is not bool or q["type"] != "noul":
            raise ValueError("invalid typed label")
        request = SystemOneRequest.model_validate({
            "state": raw["state"],
            "questions": {QUESTION: {k: v for k, v in q.items() if k not in {"label", "src"}}},
        })
        internal, meta = to_record(request)
        if meta[0]["keys"] != ["false", "true"]:
            raise ValueError("unexpected option ordering")
        rows.append((raw["_meta"]["id"], int(raw["_meta"]["group_id"]), int(label), internal))
    return rows


def verify_splits(train, validation):
    if len(train) != 256 or len(validation) != 104:
        raise ValueError("unexpected split counts")
    train_ids = {r[0] for r in train}
    val_ids = {r[0] for r in validation}
    if len(train_ids) != len(train) or len(val_ids) != len(validation) or train_ids & val_ids:
        raise ValueError("duplicate or overlapping IDs")
    if max(r[1] for r in train) >= min(r[1] for r in validation):
        raise ValueError("validation must strictly follow training")
    if any(2 * sum(r[2] for r in split) != len(split) for split in (train, validation)):
        raise ValueError("expected balanced case-control samples")


@torch.no_grad()
def extract_features(model, encodings, batch_size, name):
    """Use Kev's exact hybrid row format; keep only readout vectors, not the token activations."""
    if not model.hybrid:
        raise ValueError("expected the released hybrid model")
    decides, options = [], []
    for start in range(0, len(encodings), batch_size):
        tokens, indexes = [], []
        for enc in encodings[start:start + batch_size]:
            state, state_pos, (branch,) = rows_of(enc)
            tokens.append((state + branch["ids"], state_pos + branch["pos"]))
            indexes.append((len(state) + branch["decide"], [len(state) + i for i in branch["opts"]]))
        for h, (d, o) in zip(model._rows_hidden(tokens), indexes, strict=True):
            decides.append(h[d].cpu())
            options.append(h[o].cpu())
        if start // batch_size % 4 == 0:
            print(f"{name}: {min(start + batch_size, len(encodings))}/{len(encodings)}", flush=True)
    return torch.stack(decides), torch.stack(options)


def logits(head, decide, options):
    owner = torch.arange(len(decide), device=decide.device).repeat_interleave(2)
    return head.many(decide, options.flatten(0, 1), owner).reshape(-1, 2)


@torch.no_grad()
def probabilities(head, features, device):
    out = logits(head, *(v.to(device) for v in features)).softmax(-1).cpu()
    if not torch.isfinite(out).all() or not torch.allclose(out.sum(-1), torch.ones(len(out))):
        raise ValueError("invalid probabilities")
    return out[:, 1]


def metrics(y, probabilities):
    p = probabilities.tolist()
    return {
        "average_precision": average_precision_score(y, p),
        "auroc": roc_auc_score(y, p),
        "brier": brier_score_loss(y, p),
        "accuracy_at_0_5": sum((score > .5) == bool(label) for label, score in zip(y, p)) / len(y),
    }


def fit_head(head, features, labels, device):
    x, opts = (t.to(device) for t in features)
    y = torch.tensor(labels, device=device)
    order = torch.Generator().manual_seed(SEED)
    optimizer = torch.optim.AdamW(head.parameters(), lr=LR, weight_decay=0.01, foreach=False)
    head.train()
    history = []
    for epoch in range(EPOCHS):
        total = 0.
        for idx in torch.randperm(len(y), generator=order).split(TRAIN_BATCH):
            idx = idx.to(device)
            optimizer.zero_grad(set_to_none=True)
            loss = F.cross_entropy(logits(head, x[idx], opts[idx]), y[idx])
            if not torch.isfinite(loss):
                raise ValueError("nonfinite training loss")
            loss.backward()
            optimizer.step()
            total += float(loss.detach()) * len(idx)
        history.append(total / len(y))
        print(f"head epoch {epoch + 1}/{EPOCHS}: train cross entropy {history[-1]:.6f}", flush=True)
    head.eval()
    head.temperature = 1.0  # the released temperature does not calibrate the newly fitted head
    return history


def run(source, adapter, base, output, feature_batch):
    start = time.perf_counter()
    torch.manual_seed(SEED)
    if not torch.cuda.is_available() or not torch.cuda.is_bf16_supported():
        raise RuntimeError("CUDA with bfloat16 support is required")
    torch.cuda.reset_peak_memory_stats()
    device = "cuda"
    receipt = json.loads((source / "receipt.json").read_text(encoding="utf-8"))
    train, validation = (read_split(source, name, receipt) for name in ("train", "validation"))
    verify_splits(train, validation)
    print("Inputs verified; checking pinned weights.", flush=True)
    verify_pinned_files(adapter, base)
    ck = Checkpoint(str(adapter))
    if ck.meta.base_revision != BASE or ck.meta.base != "Qwen/Qwen3.5-0.8B-Base":
        raise ValueError("unexpected released base declaration")
    temperature = ck.meta.temperature
    ck.meta.base = str(base.resolve())  # verified local mirror; no network or remote code at runtime
    ck.meta.base_revision = None
    print("Loading released Kev with upstream bfloat16 inference options.", flush=True)
    tok, model = ck.load(device, LoadOptions(dtype=torch.bfloat16, merge=True, backend="torch"))
    model.lm.requires_grad_(False)
    enc_train = [model.encode(tok, row[3], strict=True) for row in train]
    enc_val = [model.encode(tok, row[3], strict=True) for row in validation]
    train_f = extract_features(model, enc_train, feature_batch, "train features")
    val_f = extract_features(model, enc_val, feature_batch, "validation features")
    released = probabilities(model.head, val_f, device)
    # Compare cached readouts to the unmodified Kev row forward, independently of the manual extraction.
    with torch.no_grad():
        original = model.forward(enc_val[0])[0].softmax(-1)[1].cpu()
    if not torch.allclose(original, released[0], atol=0.005, rtol=0.):
        raise ValueError(f"cached readout parity failed: {original} vs {released[0]}")
    model.head.temperature = 1.0
    released_raw = probabilities(model.head, val_f, device)
    before = {k: v.detach().cpu().clone() for k, v in model.head.state_dict().items()}
    loss_history = fit_head(model.head, train_f, [r[2] for r in train], device)
    head_state = {k: v.detach().cpu().contiguous() for k, v in model.head.state_dict().items()}
    weight_delta = sum(float((head_state[k] - before[k]).square().sum()) for k in head_state) ** .5
    if not weight_delta > 0:
        raise ValueError("pointer head did not update")
    tuned = probabilities(model.head, val_f, device)
    y = [r[2] for r in validation]
    results = {
        "scope": receipt["scope"],
        "label_zero": receipt["label_zero"],
        "warning": "These scores are not probabilities of attack and are not calibrated to LANL traffic prevalence.",
        "train_count": len(train), "validation_count": len(validation), "validation_positives": sum(y),
        "kev_source_commit": SOURCE, "kev_adapter_revision": RELEASE, "qwen_base_revision": BASE,
        "released_head_temperature": temperature, "tuned_head_temperature": 1.0,
        "recipe": {"method": "supervised pointer-head-only; bfloat16 base with merged, frozen release LoRA",
                   "seed": SEED, "epochs": EPOCHS, "lr": LR, "batch": TRAIN_BATCH,
                   "feature_batch": feature_batch, "optimizer": "AdamW", "loss": "binary two-way cross entropy"},
        "environment": {"torch": torch.__version__, "transformers": transformers.__version__,
                        "peft": peft.__version__, "accelerate": accelerate.__version__,
                        "gpu": torch.cuda.get_device_name(), "peak_allocated_bytes": torch.cuda.max_memory_allocated(),
                        "peak_reserved_bytes": torch.cuda.max_memory_reserved()},
        "elapsed_seconds": time.perf_counter() - start,
        "token_counts": {"train_max": max(len(e["ids"]) for e in enc_train),
                         "validation_max": max(len(e["ids"]) for e in enc_val)},
        "loss_history": loss_history,
        "pointer_weight_delta_l2": weight_delta,
        "released_forward_readout_parity_abs_error": abs(float(original - released[0])),
        "logistic_reference_unchanged_validation_ap": receipt["logistic_validation_ap"],
        "kev_released": metrics(y, released),
        "kev_released_raw_temperature_one": metrics(y, released_raw),
        "kev_pointer_head_tuned": metrics(y, tuned),
        "input_sha256": receipt["sha256"], "pinned_file_sha256": PINNED_FILES,
    }
    output.mkdir(parents=True, exist_ok=False)
    with (output / "validation_scores.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["event_id", "timestamp", "published_annotation", "released_score", "released_raw_score", "tuned_head_score"])
        for (event, ts, label, _), p, p_raw, p_tuned in zip(validation, released.tolist(), released_raw.tolist(), tuned.tolist()):
            writer.writerow([event, ts, label, p, p_raw, p_tuned])
    save_file(head_state, output / "tuned_pointer_head.safetensors")
    results["artifact_sha256"] = {p.name: digest(p) for p in output.iterdir()}
    (output / "metrics.json").write_text(json.dumps(results, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps(results, indent=2, allow_nan=False), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("adapter", type=Path)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--feature-batch", type=int, default=8)
    parser.add_argument("--wait-base-seconds", type=int, default=0)
    args = parser.parse_args()
    if args.wait_base_seconds:
        wait_for_base(args.base, args.wait_base_seconds)
    run(args.source, args.adapter, args.base, args.output, args.feature_batch)
