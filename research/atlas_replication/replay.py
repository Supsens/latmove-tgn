"""Generate 100 new futures and score the paired streams with frozen TGN checkpoints."""

import argparse
import base64
import copy
import gzip
import hashlib
import json
import os
import platform
import random
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

for key in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[key] = "1"
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

import numpy as np  # noqa: E402
import psutil  # noqa: E402
import torch  # noqa: E402
from threadpoolctl import threadpool_limits  # noqa: E402

from latmove_tgn.contracts import AuthEvent  # noqa: E402
from latmove_tgn.data.splits import group_atomic_batches  # noqa: E402
from latmove_tgn.datasets import authchain  # noqa: E402
from latmove_tgn.features.causal_features import CausalFeatureState, FeatureVocabulary  # noqa: E402
from latmove_tgn.features.scaling import feature_statistics, standardize  # noqa: E402
from latmove_tgn.models.base import ModelBatch, replay_batches  # noqa: E402
from latmove_tgn.models.tgn import TGNScorer  # noqa: E402
from research.atlas_decoder import decoder  # noqa: E402

DESIGN = "5814443b9aab96e33c3b7494fe6e5a09616b8e43064bedd0b2f3d6126dca264b"
FROZEN = "f72f2c90d239531d47e148e5dfc79ce5ae27a8af9b8998b54c873f74d5cb268e"
GENERATOR = "1c4fe74bc31179f6a15d13af144a1e50143ce9321f62f57091ed31eefdbbe40b"
DECODER = "dd28665a526a4ddf9068f85f6877395f63fedf7f3c1ddad3b47e148b2978728c"
METHODS = ("linkage_tgn", "linkage", "closed_types_gap", "gap", "peak")
SETTINGS = {"v1": (2026, 4000, 0.25), "v2": (2027, 6000, 0.40)}
FIT_SEEDS = ("42", "43", "44")
FAMILIES = ("DCOM", "PassTheHash", "SSH", "WMI")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def derived_seed(setup, domain):
    material = f"atlas-replication/v1/{setup}/{domain}".encode()
    return int.from_bytes(hashlib.sha256(material).digest(), "big")


def simulate(setup, seed):
    _, count, fraction = SETTINGS[setup]
    spec = authchain.AuthChainSpec(seed=seed, benign_events=count, benign_chain_fraction=fraction)
    return authchain.generate_authchain(spec)


def observations(indexed):
    return [
        AuthEvent(
            event_id=i,
            timestamp=e.timestamp,
            source_user="",
            source_host=e.source_host,
            destination_host=e.destination_host,
            authentication_type=e.authentication_type,
            logon_type=e.logon_type,
            success=e.success,
            label=0,
        )
        for i, e in indexed
    ]


def features(state, rows):
    batches = []
    for b in group_atomic_batches(rows):
        require(state.last_timestamp is None or state.last_timestamp < b.timestamp, "Split second")
        batches.append(ModelBatch(b, state.transform(b)))
        state.observe(b)
    return tuple(batches)


class Inventory(decoder.Inventory):
    """Preserve passive ordering, allowing for a duplicate sequence in a new simulation."""

    def describe(self, path, nodes):
        super().describe(path, nodes)
        self.ties[path] = (self.ties[path], decoder.digest(path))


def make_inventory(rows):
    return Inventory(
        {
            e.event_id: decoder.Observation(
                e.timestamp,
                e.source_host,
                e.destination_host,
                e.authentication_type,
                e.logon_type,
                "",
            )
            for e in rows
        }
    )


def encode(scores):
    x = np.asarray(scores, dtype="<f4")
    require(np.array_equal(x, scores), "Scores cannot be represented exactly")
    return base64.b64encode(x.tobytes()).decode("ascii")


class History:
    def __init__(self, setup, archived):
        self.setup = setup
        original = simulate(setup, SETTINGS[setup][0])
        require(
            authchain.render_digest(original)
            == hashlib.sha256(archived["csv"].encode()).hexdigest(),
            "Original fixture regeneration failed",
        )
        base = observations((i, e) for i, e in enumerate(original) if e.timestamp < 147600)
        self.offset = len(base)
        train = [e for e in base if e.timestamp < 115200]
        self.state = CausalFeatureState(FeatureVocabulary.fit(train))
        batches = features(self.state, train)
        self.mean, self.std = feature_statistics(batches)
        features(self.state, base[len(train) :])
        require(self.state.total_events == self.offset, "History count")
        self.models, self.fits, self.archived = {}, {}, archived["fits"]
        paths = HERE.parent / "atlas_families" / "results" / (setup + ".json.gz")
        require(sha(paths) == archived["archive"], "Archived checkpoint list")
        cells = json.loads(gzip.decompress(paths.read_bytes()))["cells"]
        for seed in FIT_SEEDS:
            fitting = archived["fits"][seed]
            record = next(
                c
                for c in cells
                if c["family"] == "DCOM" and c["method"] == "tgn" and c["seed"] == int(seed)
            )["provenance"]
            folder = ROOT / "artifacts" / f"scenario-runs-{setup}" / record["run"]
            checkpoint = folder / "checkpoint" / "tgn.bin"
            config = folder / "manifest.json"
            require(sha(checkpoint) == record["checkpoint"] == fitting["checkpoint"], "Weights")
            require(sha(config) == record["manifest"], "Original scaler manifest")
            metadata = json.loads(config.read_bytes())
            require(
                metadata["feature_mean"] == self.mean.tolist()
                and metadata["feature_std"] == self.std.tolist()
                and metadata["alert_threshold_rule"] == fitting["rule"],
                "Scaler or threshold changed",
            )
            model = TGNScorer.load(checkpoint)
            require(
                model.observed_event_ids == list(range(self.offset))
                and model.last_timestamp == self.state.last_timestamp
                and decoder.digest(model.memory_snapshot()) == fitting["state"]
                and model.parameter_fingerprint() == fitting["weights"],
                "Post-validation state",
            )
            self.models[seed] = model
            self.fits[seed] = dict(
                checkpoint=fitting["checkpoint"],
                state=fitting["state"],
                weights=fitting["weights"],
                rule=fitting["rule"],
                models={key: fitting["models"][key] for key in METHODS[:2]},
            )
        test = list(enumerate(original[self.offset :], self.offset))
        reference = self.score(test)
        for seed, current in reference["seeds"].items():
            frozen = archived["fits"][seed]
            require(current["scores"] == encode(frozen["scores"]), "Original mixed scores differ")
            require(
                all(current["orders"][k] == frozen["orders"][k] for k in METHODS),
                "Original mixed rankings differ",
            )
        print(setup, "original CSV, scores and rankings reproduced", self.offset, flush=True)

    def frozen(self):
        return dict(
            offset=self.offset, fits=self.fits, mean=self.mean.tolist(), std=self.std.tolist()
        )

    def score(self, indexed):
        rows = observations(indexed)
        ids = tuple(e.event_id for e in rows)
        require(ids[0] >= self.offset and tuple(sorted(set(ids))) == ids, "ID overlap")
        require(147600 <= rows[0].timestamp <= rows[-1].timestamp < 172800, "Test horizon")
        raw = features(copy.deepcopy(self.state), rows)
        batches = standardize(raw, self.mean, self.std)
        pool = make_inventory(rows)
        counts = Counter(h for h, _ in pool.ties.values())
        output = dict(
            events=len(rows),
            ids=decoder.digest(ids),
            candidates=len(pool.paths),
            duplicates=sum(n - 1 for n in counts.values()),
            seeds={},
        )
        for seed in FIT_SEEDS:
            model = copy.deepcopy(self.models[seed])
            frozen = self.fits[seed]
            scores = replay_batches(model, batches)
            require(
                tuple(model.observed_event_ids[self.offset :]) == ids
                and model.parameter_fingerprint() == frozen["weights"]
                and decoder.digest(self.models[seed].memory_snapshot()) == frozen["state"],
                "Unexpected state or parameter change",
            )
            derived = pool.matrix(dict(zip(ids, scores.tolist(), strict=True)))
            # The unchanged decoder API constructs all variants together. Keep
            # only the five prespecified rankings. No account input is supplied.
            rankings = pool.rank(derived, self.archived[seed]["models"])
            output["seeds"][seed] = dict(
                scores=encode(scores),
                orders={name: decoder.digest(rankings[name]) for name in METHODS},
            )
        return output

    def draw(self, j):
        simulation = derived_seed(self.setup, f"{j}/future")
        fresh = simulate(self.setup, simulation)
        test = [e for e in fresh if e.timestamp >= 147600]
        labels = defaultdict(set)
        for e in test:
            if e.path_id:
                labels[e.technique].add(e.path_id)
        require(
            set(labels) == set(FAMILIES) and all(len(t) == 30 for t in labels.values()),
            "Unexpected simulated test scope",
        )
        keep = {}
        for family in FAMILIES:
            rng = random.Random(derived_seed(self.setup, f"{j}/keep/{family}"))
            keep[family] = rng.choice(sorted(labels[family]))
        full = list(enumerate(test, self.offset))
        sparse = [(i, e) for i, e in full if not e.path_id or e.path_id in keep.values()]
        return dict(
            draw=j,
            generator=str(simulation),
            csv_sha256=authchain.render_digest(fresh),
            keep=keep,
            full=self.score(full),
            sparse=self.score(sparse),
        )


def write(path, ledger):
    data = json.dumps(ledger, separators=(",", ":"), allow_nan=False).encode()
    temporary = path.with_suffix(".writing")
    temporary.write_bytes(gzip.compress(data, compresslevel=4, mtime=0))
    temporary.replace(path)


def run(out, self_check, resume):
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    start = time.monotonic()
    process = psutil.Process()
    source = HERE.parent / "atlas_decoder/results/ledger.json.gz"
    require(
        sha(HERE / "PROTOCOL.md") == DESIGN == (HERE / "PROTOCOL.sha256").read_text().split()[0]
        and sha(Path(authchain.__file__)) == GENERATOR
        and sha(Path(decoder.__file__)) == DECODER
        and sha(source) == FROZEN,
        "Protocol or archived inputs changed",
    )
    archived = json.loads(gzip.decompress(source.read_bytes()))
    stages = {k: History(k, archived[k]) for k in SETTINGS}
    if self_check:
        return
    seeds = {derived_seed(k, f"{j}/future") for k in SETTINGS for j in range(1, 51)}
    require(len(seeds) == 100 and min(seeds) > 2**64, "Non-unique simulation seed")
    definition = dict(
        protocol=DESIGN,
        decoder=DECODER,
        frozen=FROZEN,
        generator=GENERATOR,
        replay=sha(Path(__file__)),
        python=platform.python_version(),
        numpy=np.__version__,
        torch=str(torch.__version__),
        histories={k: stage.frozen() for k, stage in stages.items()},
    )
    path = out / "ledger.json.gz"
    if resume:
        ledger = json.loads(gzip.decompress(path.read_bytes()))
        require(ledger["definition"] == definition, "Changed run")
    else:
        out.mkdir(parents=True, exist_ok=False)
        ledger = dict(definition=definition, draws={k: [] for k in stages})
    for k, stage in stages.items():
        rows = ledger["draws"][k]
        require([r["draw"] for r in rows] == list(range(1, len(rows) + 1)), "Draw order")
        for j in range(len(rows) + 1, 51):
            rows.append(stage.draw(j))
            rss = process.memory_info().rss
            require(rss < 2_000_000_000, "Working memory exceeds allocation")
            if j % 5 == 0 or j == 1:
                write(path, ledger)
                elapsed = round(time.monotonic() - start)
                print(k, j, "of 50", elapsed, "s", rss // 1_000_000, "MB RSS", flush=True)
    print("Complete", sha(path), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE / "results")
    parser.add_argument("--self-check", action="store_true")
    parser.add_argument("--resume", action="store_true")
    opt = parser.parse_args()
    with threadpool_limits(limits=1):
        run(opt.out, opt.self_check, opt.resume)
