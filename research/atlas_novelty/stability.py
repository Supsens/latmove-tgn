"""Compare the fresh full models to retained checkpoints and repeat one CPU fit."""

import argparse
import gzip
import json
import tempfile
from pathlib import Path

from protocol import PINS, SEEDS, check, id_hash, sha
from train import ROOT, TGNScorer, fit


def archives(fixture, seed):
    location = ROOT / "artifacts" / f"scenario-runs-{fixture}"
    common = None
    files = {}
    for family in ("DCOM", "PassTheHash", "SSH", "WMI"):
        (folder,) = location.glob(f"tgn-s{seed}-hold{family}-b50000-*")
        binary = folder / "checkpoint/tgn.bin"
        manifest = (folder / "manifest.json").read_bytes()
        record = json.loads(manifest)
        scorer = TGNScorer.load(binary)
        check(record["scenario_digest"] == PINS[fixture][1], "Different archived fixture")
        check(record["held_out_technique"] == family and record["seed"] == seed, "Archive index")
        check(
            (
                scorer.epochs,
                scorer.seed,
                scorer.hidden_dim,
                scorer.learning_rate,
                scorer.feature_dim,
                scorer.neighbor_limit,
                scorer.negative_count,
            )
            == (10, seed, 32, 0.01, 11, 10, 1),
            "Unmatched TGN configuration",
        )
        check(all(scorer.ablation_flags.values()), "Disabled TGN components")
        n = record["train_event_count"]
        state = dict(
            ids=[id_hash(scorer.observed_event_ids[:n]), id_hash(scorer.observed_event_ids[n:])],
            mean=record["feature_mean"],
            std=record["feature_std"],
            rule=record["alert_threshold_rule"],
            losses=scorer.training_losses,
            weights=scorer.parameter_fingerprint(),
        )
        if common is not None:
            check(common == state, "Archived pre-test models differ between family slices")
        common = state
        files[family] = dict(
            run=folder.name, checkpoint=sha(binary.read_bytes()), manifest=sha(manifest)
        )
    return dict(**common, fixture=fixture, seed=seed, files=files)


def main(fits):
    destination = fits / "stability.json"
    check(not destination.exists(), "Choose a fit folder without a previous stability record")
    archive = []
    for v in PINS:
        for seed in SEEDS:
            item = archives(v, seed)
            archive.append(item)
            print(v, seed, "archived rules and weights agree across four slices", flush=True)
    key = ("v1", "full", "all", 42)
    with tempfile.TemporaryDirectory(dir=fits) as tmp:
        name, seconds = fit(key, Path(tmp))
        repeated = gzip.decompress((Path(tmp) / name).read_bytes())
        first = gzip.decompress((fits / name).read_bytes())
        check(repeated == first, "Fresh CPU refit did not repeat the first fit")
        result = dict(archive=archive, repeat=dict(key=key, sha256=sha(repeated)))
        print(name, "matched byte-for-byte after decompression", seconds, "s")
    destination.write_bytes(json.dumps(result, separators=(",", ":"), allow_nan=False).encode())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fits", required=True, type=Path)
    main(parser.parse_args().fits)
