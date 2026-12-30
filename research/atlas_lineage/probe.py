"""CPU-only provenance controls. Requires the full project and retained checkpoints."""
# ruff: noqa: E402

import argparse
import base64
import gzip
import hashlib
import json
import math
import os
import pickletools
import platform
import sys
import zipfile
from dataclasses import asdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
NOVELTY = HERE.parent / "atlas_novelty"
os.environ["CUDA_VISIBLE_DEVICES"] = ""
os.environ["POLARS_MAX_THREADS"] = "1"
sys.path.insert(0, str(NOVELTY))
from train import (
    BUDGET,
    PINS,
    TGNScorer,
    check,
    design,
    np,
    partitions,
    provenance,
    read,
    replay_batches,
    select_threshold_for_alert_budget,
    sha,
    torch,
)

from latmove_tgn.datasets.scenario_adapter import ScenarioAdapter, temporal_leave_one_technique_out
from latmove_tgn.datasets.scenario_pipeline import prepare_scenario_data, scenario_event_ids
from latmove_tgn.evaluation.evaluator import _without_labels

torch.set_num_interop_threads(1)


def blob(array):
    return base64.b64encode(np.asarray(array, dtype="<f4").tobytes()).decode("ascii")


def fingerprint(tensors):
    digest = hashlib.sha256()
    for k, x in sorted(tensors.items()):
        digest.update(k.encode())
        digest.update(x.tobytes())
    return digest.hexdigest()


def initialized(network, seed):
    """Compare two evaluations of the same affine map from seeded unit uniforms."""
    gen = torch.Generator(device="cpu").manual_seed(seed)
    native, once, split = {}, {}, {}
    for k, t in network.named_parameters():
        if k.startswith("memory_updater."):
            fan = network.hidden_dim
        elif t.ndim > 1:
            fan = t.shape[1]
        b = np.float32(1 / math.sqrt(fan))
        u = torch.rand(t.shape, device="cpu", dtype=torch.float32, generator=gen).numpy()
        split[k] = np.float32(np.float32(u * (2 * b)) - b)
        once[k] = np.float32((u.astype("float64") - 0.5) * (2 * b))
        native[k] = t.detach().numpy()
    check(torch.equal(gen.get_state(), torch.get_rng_state()), "Different random draws")
    return {
        "native": fingerprint(native),
        "once": fingerprint(once),
        "split": fingerprint(split),
    }, once


class Controlled(TGNScorer):
    one_round = False

    def _build(self, batches):
        super()._build(batches)
        self.hashes, once = initialized(self.network, self.seed)
        if self.one_round:
            with torch.no_grad():
                for k, t in self.network.named_parameters():
                    t.copy_(torch.from_numpy(once[k]))
        self.initial = self.parameter_fingerprint()
        self.column = self.network.edge_encoder.projection[0].weight[:, 8].detach().clone()


def prepare(v, ledger):
    path = ROOT / "data/scenarios" / PINS[v][0] / "authchain.csv"
    raw = path.read_bytes()
    check(ledger["csv"][v].encode() == raw, "Changed CSV")
    parts = partitions(read(v, raw), v, "full", "all")
    (train, val, _), details = design(parts)
    spec = json.loads(path.with_name("authchain_manifest.json").read_bytes())
    events = ScenarioAdapter(path).events()
    split = temporal_leave_one_technique_out(
        events,
        "DCOM",
        train_end=spec["train_end"],
        validation_end=spec["validation_end"],
        known_techniques=tuple(spec["known_techniques"]),
    )
    legacy = prepare_scenario_data(split, scenario_event_ids(events))
    for a, b in ((train, legacy.train), (val, legacy.validation)):
        for new, old in zip(a, _without_labels(b), strict=True):
            check(np.array_equal(new.features, old.features), "Feature mismatch")
            check(not new.features[:, 8].any(), "Nonzero self-loop input")
            for x, y in zip(new.events.events, old.events.events, strict=True):
                check(
                    (x.event_id, x.timestamp, x.source_host, x.destination_host, x.label)
                    == (y.event_id, y.timestamp, y.source_host, y.destination_host, 0),
                    "Order changed",
                )
    for item in ledger["fits"]:
        if item["key"][:2] == [v, "full"]:
            check(item["design"] == details, "Disagrees with fresh study inputs")
    return train, val


def replay(model, train, val):
    model.reset_state()
    for batch in train:
        model.observe(batch)
    scores = replay_batches(model, val)
    rule = select_threshold_for_alert_budget(scores, BUDGET)
    return dict(scores=blob(scores), cut=asdict(rule))


def archive(row, train, val):
    v, seed = row["fixture"], row["seed"]
    ids = set()
    for files in row["files"].values():
        folder = ROOT / "artifacts" / f"scenario-runs-{v}" / files["run"]
        path = folder / "checkpoint/tgn.bin"
        check(sha(path.read_bytes()) == files["checkpoint"], "Checkpoint changed")
        check(sha((folder / "manifest.json").read_bytes()) == files["manifest"], "Manifest changed")
        ids.add(files["checkpoint"])
    check(len(ids) == 1, "Family checkpoints differ")
    with zipfile.ZipFile(path) as z:
        body = z.read("tgn.bin/data.pkl")
        fields = {v for op, v, _ in pickletools.genops(body) if op.name == "BINUNICODE"}
        check("cpu" in fields and not any(f.startswith("cuda") for f in fields), "Device tags")
        check("negative_count" not in fields, "Unexpected sampler metadata")
    old = TGNScorer.load(path)
    check(old.parameter_fingerprint() == row["weights"], "Checkpoint weights")
    check(old.training_losses == row["losses"], "Archived losses")
    m = Controlled(seed, epochs=10, device="cpu")
    m._build(train)
    check(m.node_to_index == old.node_to_index, "Changed host map")
    check(m.ablation_flags == old.ablation_flags, "Changed model flags")
    m.network.load_state_dict(old.network.state_dict())
    result = replay(m, train, val)
    check(m.parameter_fingerprint() == row["weights"], "Replay changed weights")
    check(m.memory_snapshot()[1:] == old.memory_snapshot()[1:], "Integer state mismatch")
    check(set(m.memory) == set(old.memory) == set(range(1, 166)), "Unexpected node coverage")

    def memory(net):
        return blob(torch.stack([net.memory[k] for k in sorted(net.memory)]).numpy())

    return dict(
        fixture=v,
        seed=seed,
        checkpoint=ids.pop(),
        initial=m.hashes,
        parameters={k: blob(t.numpy()) for k, t in old.network.state_dict().items()},
        saved=memory(old),
        rebuilt=memory(m),
        **result,
    )


def fit(v, train, val, threads, once, epochs):
    torch.set_num_threads(threads)
    m = Controlled(42, epochs=epochs, device="cpu")
    m.one_round = once
    m.fit(train)
    check(
        torch.equal(m.network.edge_encoder.projection[0].weight[:, 8], m.column), "Column updated"
    )
    result = dict(
        fixture=v,
        seed=42,
        threads=torch.get_num_threads(),
        epochs=epochs,
        rounding="once" if once else "native",
        initial=m.initial,
        losses=m.training_losses,
        weights=m.parameter_fingerprint(),
        column=blob(m.column.numpy()),
    )
    if epochs == 10:
        result.update(replay(m, train, val))
    print(v, threads, result["rounding"], epochs, result["losses"][0], flush=True)
    torch.set_num_threads(1)
    return result


def run():
    raw = (NOVELTY / "results/ledger.json.gz").read_bytes()
    ledger = json.loads(gzip.decompress(raw))
    current = provenance()
    check(current["sha256"] == ledger["code"]["sha256"], "Training code differs from ledger")
    output = dict(
        source=sha(raw),
        code=sha(Path(__file__).read_bytes()),
        environment=dict(
            platform=platform.system(),
            machine=platform.machine(),
            torch=current["torch"],
            torchBuild=torch.version.git_version,
            numpy=current["numpy"],
            python=current["python"],
            backend=torch.__config__.parallel_info(),
        ),
        frozen=[],
        fits=[],
    )
    for v in PINS:
        train, val = prepare(v, ledger)
        for row in ledger["stability"]["archive"]:
            if row["fixture"] == v:
                output["frozen"].append(archive(row, train, val))
                print(v, row["seed"], "checked archive and rebuilt memory", flush=True)
        for threads in (1, 2, 3) if v == "v1" else (1,):
            output["fits"].append(fit(v, train, val, threads, False, 1))
        output["fits"].append(fit(v, train, val, 1, True, 10 if v == "v1" else 1))
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path, help="New evidence file (.json.gz)")
    args = parser.parse_args()
    check(not args.out.exists(), "Choose a new output file")
    payload = gzip.compress(
        json.dumps(run(), separators=(",", ":"), allow_nan=False).encode(), mtime=0
    )
    with args.out.open("xb") as f:
        f.write(payload)
    print("Evidence bytes", len(payload), flush=True)
