"""Offline, label-free Kev-0.8B representations for first-alert GUIDE triage.

Launch with the project Python; the private worker runs in a separate process
with the exact local Kev libraries, leaving the project's environment untouched.
"""

import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
BUILD = ROOT / ".build"
BASE, RELEASE = BUILD / "kev-local-base", BUILD / "kev-local-release"
TUNED = ROOT / "results_tgn_jev_study/kev_pointer_rtx3050_seed42/tuned_pointer_head.safetensors"
OVERLAYS = tuple(BUILD / n for n in ("kev-py311-overlay", "kev-py311-peft", "kev-pinned-modules"))
SOURCE_REV = "6b719c3c3f367295f6ef336f4f751cf5ff970abc"
BASE_REV = "dc7cdfe2ee4154fa7e30f5b51ca41bfa40174e68"
RELEASE_REV = "bf75a6a8848ea6960ff2ed108d9ed44c2941174f"
SOURCE_HASH = "3952c9f96bd88b7050130b5400d92807ff30101c52d3f0d0c03dd558238bce39"
FILES = {
    BASE / "config.json": "b90b86f35c8e6925ef74ee04d0e758f0a845c83a42089ad82bbaa948de9b4204",
    BASE / "model.safetensors-00001-of-00001.safetensors": "c2b1e5a17d9c1e27685d92ed9b382911ebb99955ecd89052d1721241adfbab6c",
    BASE / "model.safetensors.index.json": "ce9a885efdf27d3664fdef5d512ad365216f1074051ef840c7cd8e5431495d0a",
    BASE / "tokenizer.json": "fe000e3ed39ed12b8d2481d527d44f93c65d37e87645d2dcc80d1bf9d50d2927",
    BASE / "tokenizer_config.json": "e611fbccc7c29ef3b1cafb1cb7ea548d189968632901d678fd62be68c47885de",
    RELEASE / "adapter_config.json": "748acb2cda88454cb1ba69d745ba336f3fcb5486eac349e90960c8b8d8d3e854",
    RELEASE / "adapter_model.safetensors": "9b908623acb162118575f4e7a94524f9c139c335be4bfb74d6cfceca01e1885a",
    RELEASE / "head.pt": "f400bd12802b2b105ae45d6b03774a158a3db4fccff42413734ddca2e5c920b6",
    TUNED: "3ae667378c2a6230fcf98163ce0354f1ca68665f470c06d5f1b5dc9789cbb327",
}
QUESTION = "Based only on this first security alert, is the incident a true positive rather than a benign or false positive?"
_FIELDS = ("Alert category", "Detector code", "Evidence types", "Evidence rows", "Distinct types", "Linked devices", "Linked accounts")
_GRADE = re.compile(r"true[ _-]*positive|false[ _-]*positive|benign[ _-]*positive|incident[ _-]*grade|analyst[ _-]*verdict", re.I)
_TOKEN_LIST = re.compile(r"[A-Za-z0-9][A-Za-z0-9_. -]*(?:, *[A-Za-z0-9][A-Za-z0-9_. -]*)*")
_DETECTORS = re.compile(r"(?:none|[0-9]+(?:, *[0-9]+)*)")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read_states(path):
    import polars as pl
    schema = pl.read_parquet_schema(path)  # Reject unexpected columns before reading row data.
    if list(schema) != ["signature", "state"] or not schema["signature"].is_integer() or schema["state"] != pl.String:
        raise ValueError("require only integer signature and string state")
    frame = pl.read_parquet(path, columns=["signature", "state"])
    states = frame["state"].to_list()
    if not states or frame["signature"].to_list() != list(range(len(states))) or len(set(states)) != len(states):
        raise ValueError("require dense ordered signatures over unique states")
    for idx, state in enumerate(states):
        lines = state.split("\n") if isinstance(state, str) else []
        if (len(lines) != len(_FIELDS) or _GRADE.search(state)
                or any(not line.startswith(key + ": ") for line, key in zip(lines, _FIELDS))):
            raise ValueError(f"unexpected first-alert schema or grade in signature {idx}")
        fields = [line[len(key)+2:] for key, line in zip(_FIELDS, lines)]
        if (not _TOKEN_LIST.fullmatch(fields[0]) or not _DETECTORS.fullmatch(fields[1])
                or not _TOKEN_LIST.fullmatch(fields[2])
                or not all(re.fullmatch(r"0|[1-9][0-9]*", value) for value in fields[3:])):
            raise ValueError(f"invalid first-alert field in signature {idx}")
    return states


def verify_source():
    source = OVERLAYS[-1] / "kev"
    raw = b"".join(p.name.encode() + b"\x00" + hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).digest()
                   for p in sorted(source.glob("*.py")))
    if hashlib.sha256(raw).hexdigest() != SOURCE_HASH:
        raise ValueError("local Kev inference source differs from pinned release")


def equal_length_batches(lengths, size):
    """Pad the final *batch* with duplicate rows; never pad or mix token lengths."""
    groups = {}
    for i, length in enumerate(lengths):
        groups.setdefault(length, []).append(i)
    for length, indices in sorted(groups.items()):
        for start in range(0, len(indices), size):
            ids = indices[start:start + size]
            yield length, ids + [ids[-1]] * (size - len(ids)), len(ids)


def worker(path, out):
    import importlib.metadata
    import numpy as np
    states = read_states(path)
    verify_source()
    for pinned, expected in FILES.items():
        if digest(pinned) != expected:
            raise ValueError(f"model SHA-256 mismatch: {pinned.name}")
    import torch
    import kev
    from kev.api import SystemOneRequest, to_record
    from kev.checkpoint import Checkpoint, LoadOptions
    from kev.model import rows_of
    from safetensors.torch import load_file

    versions = {n: importlib.metadata.version(n) for n in
                ("torch", "transformers", "peft", "accelerate", "huggingface-hub", "tokenizers", "safetensors")}
    if versions != {"torch": "2.11.0+cu128", "transformers": "5.17.0", "peft": "0.21.0",
                    "accelerate": "1.15.0", "huggingface-hub": "1.32.0", "tokenizers": "0.23.2",
                    "safetensors": "0.8.0"} or Path(kev.__file__).resolve().parent != OVERLAYS[-1] / "kev":
        raise RuntimeError(f"incorrect local pinned dependency environment: {versions}")
    if not torch.cuda.is_available() or not torch.cuda.is_bf16_supported():
        raise RuntimeError("pinned scoring route requires a BF16 CUDA device")
    torch.manual_seed(42)
    torch.backends.cudnn.benchmark = False
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    ck = Checkpoint(str(RELEASE))
    if ck.meta.base != "Qwen/Qwen3.5-0.8B-Base" or ck.meta.base_revision != BASE_REV:
        raise ValueError("unexpected base declaration in the verified release")
    ck.meta.base, ck.meta.base_revision = str(BASE), None
    tok, model = ck.load("cuda", LoadOptions(dtype=torch.bfloat16, merge=True, backend="torch"))
    model.requires_grad_(False).eval()
    if not model.hybrid or model.head.temperature != 2.3510958125672174:
        raise ValueError("unexpected release architecture or temperature")
    fitted = copy.deepcopy(model.head)
    fitted.load_state_dict(load_file(str(TUNED), device="cpu"), strict=True)
    fitted.temperature = 1.0
    fitted.requires_grad_(False).eval()

    n = len(states)
    embedding = np.empty((n, 1024), dtype=np.float32)
    released, lanl_tuned = (np.empty(n, dtype=np.float32) for _ in range(2))
    parity = 0.0
    start = time.perf_counter()
    def encode(state):
        req = SystemOneRequest.model_validate({"state": state, "questions": {
            "first_alert_triage": {"type": "noul", "instructions": QUESTION}}})
        record, meta = to_record(req)
        if len(meta) != 1 or meta[0]["keys"] != ["false", "true"]:
            raise ValueError("unexpected Kev option order")
        enc = model.encode(tok, record, strict=True)
        prefix, positions, (branch,) = rows_of(enc)
        return (enc, (prefix + branch["ids"], positions + branch["pos"]),
                len(prefix) + branch["decide"], [len(prefix) + k for k in branch["opts"]])

    def read(batch):
        rows = [e[1] for e in batch]
        if len({len(row[0]) for row in rows}) != 1:
            raise ValueError("never mix token lengths")
        hidden = model._rows_hidden(rows)
        decide = torch.stack([h[e[2]] for h, e in zip(hidden, batch, strict=True)])
        opts = torch.stack([h[e[3]] for h, e in zip(hidden, batch, strict=True)]).flatten(0, 1)
        owner = torch.arange(len(batch), device="cuda").repeat_interleave(2)
        scores = [head.many(decide, opts, owner).view(-1, 2).softmax(-1)[:, 1] for head in (model.head, fitted)]
        return decide.cpu().numpy(), torch.stack(scores, dim=1).cpu().numpy()

    # Fixed synthetic calibration of numerical geometry only; never select geometry by label or metric.
    toy = [encode(f"Alert category: {category}\nDetector code: {detector}\nEvidence types: User\nEvidence rows: 1\n"
                  "Distinct types: 1\nLinked devices: 0\nLinked accounts: 1")
           for category, detector in (("Discovery", 111), ("Execution", 222))]
    checks = {"per_head_abs_error_limit": .015, "embedding_cosine_minimum": .999,
              "synthetic_trials": [], "per_length_validations": {}}

    def agreement(h, scores, ref_h, ref_scores):
        cosine = (h * ref_h).sum(axis=1) / (np.linalg.norm(h, axis=1) * np.linalg.norm(ref_h, axis=1))
        err = np.abs(scores - ref_scores).max(axis=0)
        if not np.isfinite(cosine).all() or not np.isfinite(err).all():
            raise ValueError("non-finite numeric geometry check")
        return {"released_abs_error": float(err[0]), "lanl_tuned_abs_error": float(err[1]),
                "embedding_min_cosine": float(cosine.min()),
                "pass": bool(err.max() <= .015 and cosine.min() >= .999)}

    with torch.inference_mode():
        refs = [read([t]) for t in toy]
        # Original forward has an independent construction of readout offsets and head call.
        for t, (_, rs) in zip(toy, refs, strict=True):
            for j, head in enumerate((model.head, fitted)):
                original = model.head
                try:
                    model.head = head
                    delta = abs(float(model.forward(t[0])[0].softmax(-1)[1]) - float(rs[0, j]))
                finally:
                    model.head = original
                if not np.isfinite(delta) or delta > 1e-5:
                    raise ValueError(f"canonical single-row pointer parity failed ({delta})")
                parity = max(parity, delta)
        same_len = len(toy[0][1][0]) == len(toy[1][1][0])
        probes = toy if same_len else toy[:1]
        ref_h, ref_scores = [np.concatenate([r[k] for r in refs[:len(probes)]]) for k in (0, 1)]
        selected_batch = 1
        for size in (16, 8, 4, 2):
            try:
                t0 = time.perf_counter()
                h, scores = read((probes * size)[:size])
                run_seconds = time.perf_counter() - t0
                diff = agreement(h, scores, np.tile(ref_h, (size // len(probes), 1)),
                                 np.tile(ref_scores, (size // len(probes), 1)))
                trial = {"batch_size": size, "seconds": run_seconds, **diff}
            except torch.OutOfMemoryError:
                torch.cuda.empty_cache()
                trial = {"batch_size": size, "pass": False, "reason": "CUDA out of memory"}
            checks["synthetic_trials"].append(trial)
            if trial["pass"]:
                selected_batch = size
                break
        print(f"Kev synthetic geometry: {checks['synthetic_trials']}; selected={selected_batch}", flush=True)
        rows = [encode(state) for state in states]
        lengths = [len(e[1][0]) for e in rows]
        # Retain the dense signature position when regrouping equal-length states.
        processed, next_log = 0, 200
        for length, indices, actual in equal_length_batches(lengths, selected_batch):
            batch = [rows[i] for i in indices]
            if length not in checks["per_length_validations"]:
                if selected_batch == 1 or actual == 1:
                    info = {"pass": False, "reason": "single-row geometry"}
                else:
                    try:
                        ref = read([batch[0]])
                        h, scores = read(batch)
                        info = agreement(h[:1], scores[:1], *ref)
                    except torch.OutOfMemoryError:
                        torch.cuda.empty_cache()
                        info = {"pass": False, "reason": "CUDA out of memory"}
                checks["per_length_validations"][length] = info
            if checks["per_length_validations"][length]["pass"]:
                h, scores = read(batch)
            else:
                individual = [read([e]) for e in batch[:actual]]
                h, scores = [np.concatenate([r[k] for r in individual]) for k in (0, 1)]
            which = indices[:actual]
            embedding[which] = h[:actual]
            released[which], lanl_tuned[which] = scores[:actual, 0], scores[:actual, 1]
            processed += actual
            if processed >= next_log or processed == n:
                print(f"Kev: {processed}/{n} unique first alerts, {processed/(time.perf_counter()-start):.2f}/s", flush=True)
                next_log = (processed // 200 + 1) * 200
    if not np.isfinite(embedding).all() or not all(np.isfinite(a).all() and np.all((0 <= a) & (a <= 1))
                                                   for a in (released, lanl_tuned)):
        raise ValueError("non-finite embedding or invalid scores")
    out.mkdir(parents=True, exist_ok=True)
    archive = out / "representations.npz"
    with archive.open("xb") as stream:
        np.savez(stream, signature=np.arange(n, dtype=np.int64), embedding=embedding,
                 released=released, lanl_tuned=lanl_tuned)
    receipt = {"schema": "guide-kev-frozen-encoder/v1", "n_states": n, "prompt": QUESTION,
               "schema_fields": list(_FIELDS), "device": torch.cuda.get_device_name(), "versions": versions,
               "python": sys.version.split()[0], "cuda": torch.version.cuda, "dtype": "BF16 backbone, float32 hidden/readout",
               "options": ["false", "true"], "temperatures": {"released": model.head.temperature, "lanl_tuned": fitted.temperature},
               "base_revision": BASE_REV, "release_revision": RELEASE_REV, "upstream_source_commit": SOURCE_REV,
               "source_module_tree_sha256": SOURCE_HASH, "files_sha256": {p.name: h for p, h in FILES.items()},
               "encoder_sha256": digest(Path(__file__)), "states_sha256": digest(path), "representations_sha256": digest(archive),
               "backend": "local PyTorch CUDA, merged release LoRA; equal token lengths, single-row fallback",
               "batch_size": selected_batch, "max_tokens": max(lengths), "parity_max_abs_error": parity,
               "batch_geometry_check": checks,
               "elapsed_scoring_seconds": time.perf_counter() - start,
               "embedding": "final hidden state at the single decision token before either pointer head",
               "score": "positive option softmax mass under fixed triage question, not calibrated incident risk",
               "tuned_scope": "imported supervised LANL annotation pointer head; zero GUIDE fitting"}
    with (out / "encoder.json").open("x", encoding="utf8") as stream:
        json.dump(receipt, stream, indent=2, allow_nan=False)
        stream.write("\n")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--states", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    args = p.parse_args()
    path, out = args.states.resolve(), args.out.resolve()
    if any((out / f).exists() for f in ("representations.npz", "encoder.json")):
        raise FileExistsError(f"refusing to overwrite existing encoder output: {out}")
    if args.worker:
        worker(path, out)
        return
    for overlay in OVERLAYS:
        if not overlay.is_dir():
            raise FileNotFoundError(f"missing local Kev overlay: {overlay}")
    python = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, OVERLAYS)), PYTHONDONTWRITEBYTECODE="1",
               HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1", TOKENIZERS_PARALLELISM="false")
    subprocess.run([str(python), "-B", "-u", "-m", "research.guide_kev_v1.encoder", "--worker",
                    "--states", str(path), "--out", str(out)], env=env, cwd=ROOT, check=True)


if __name__ == "__main__":
    main()
