"""Rebuild a shareable set of scorecards locally from the retained project evidence."""
import argparse
import csv
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "results_final_delivery"
DEFAULT_OUT = ROOT / "delivery/results"
# Fixed releases, not "latest available". A missing input never downgrades the release.
PINS = {
    "multisite": ("multisite_publication_v1/receipt.json",
                  "8d1f2c62717aa1a0ffb2d25c0d2bbeac0aa81d590ac78f6a23e902729b489b35"),
    "multisite_paths": ("multisite_paths/comparison-receipt.json",
                        "434f98a6f68f18c8a7ae9a6d59554c546c236e64c5aa660eb8ff54fd3b29cf94"),
    "fresh": ("fresh_auth_publication_v1/receipt.json",
              "3db4e289c3871db71fe9c1015a498641b16b031e9edb81b26245ee07567b3d83"),
    "shadow": ("supervised_shadow_publication_v1/receipt.json",
               "798652afff128e56d32fe25735ae1b2c6e8891cb41f5fba4372979fcd995456b"),
    "authchain": ("authchain_holdouts_v1/receipt.json",
                  "8b81a359a45754c1cbcd674940fbfe09d5ddf6129e2b9c31b59ec5c4185990ab"),
    "offline": ("offline/provenance.json",
                "8f69b02d5eca79c5fe2cf6461a32d2be73aabe6837a094acc2a88d2a67cba40f"),
    "time": ("external_time_sensitivity/provenance.json",
             "c1e853725da6f5966ab11de5001f22f308625806738071031e7794096d718f4c"),
    "external": ("cloud/external_classical_graph_ablation_attention_v1/receipt.json",
                 "022fab117ec0461c797bb53eb003a45c68cb93f837553f542da4ea8d727b2e5f"),
    "external_stages": ("cloud/external_classical_graph_ablation_attention_v1/cloud_audit.json",
                        "278b820a0d735daae00a87296eccdf121480906af5e3c4ebf406159f523c3595"),
    "panel": ("cloud/external_cpu_panel/accepted_v2/receipt.json",
              "d27a1b505f9dda1ce57072ef37b139dddc84a59f132a70297b6a3caac597f650"),
    "queue": ("lanl_kev_queue_v1/receipt.json",
              "f3baffbccfb71180606d600fd0520ada7b9839de8b169c353e576e435581c611"),
    "fusion": ("logistic_tgn_fusion_v1/receipt.json",
               "c99c3946e52eb7555b61446b2c87d36685f7b9bd3a81302502ce2680ab964023"),
    "paths": ("path_generalization_v1/receipt.json",
              "ef88f34beed071060dfe421bd1dc9f1d90800ddf147c42710dca2ed2ce554e4d"),
    "controls": ("cloud/lanl_logistic_scorecard/receipt.json",
                 "19a4cbd200b98472b7535df189de6c9bf721ac54ed1aeddc0b83efd664b6f990"),
}
# Public name, generating recipe, product, what the recipe actually verifies.
TABLES = [
    ("multisite/ranking.csv","multisite","ranking.csv","Two training regimes, six matched arms, five evaluation endpoints; AP plus actual frozen alert counts. Two previously unused publishers."),
    ("multisite/neural_seeds.csv","multisite","neural_seeds.csv","All three individual neural seeds, not three independent test sites or a best-seed selection."),
    ("multisite/contrasts.csv","multisite","contrasts.csv","Within-endpoint paired descriptive AP and count differences for the extra source and graph contribution to stacking."),
    ("multisite/chain_coverage.csv","multisite_paths","comparison.csv","Steps and groups covered by a fixed event queue; no continuous multi-edge paths in this publisher test denominator."),
    ("new_datasets/ranking.csv","fresh","ranking.csv",
     "Independent score-ledger AP and cutoff counts on three new external authentication sources, with subgroup and competition ranks."),
    ("new_datasets/coverage.csv","fresh","coverage.csv",
     "Source-specific event populations, publisher targets and exclusions. Missing labels and excluded files are not counted as negatives."),
    ("new_datasets/workload.csv","fresh","workload.csv",
     "All five frozen cutoffs on real SSH logs for two sites; label rules are circular so no accuracy rank is computed."),
    ("supervised_shadow/comparison.csv", "shadow", "comparison.csv",
     "Three populations, five arms each; independent AP and alert counts on the archived predictions."),
    ("supervised_shadow/daily.csv", "shadow", "daily.csv",
     "Day-level sensitivity on the same events with the frozen LANL validation rules."),
    ("authchain/heldout_techniques.csv", "authchain", "comparison.csv",
     "Historical synthetic holdout index; 96 PR curves reintegrated. Conflicting means withheld."),
    ("authchain_path/family_comparison.csv", "paths", "family_comparison.csv",
     "Four held-out families, base TGN and GRU on two fixtures. Five repeated seeds; first-event and prefix checks restricted to the three retained seeds."),
    ("authchain_path/seed_cells.csv", "paths", "seed_cells.csv",
     "80 aggregate seed cells; original chains confirm 48, remaining 32 index-only. No first-event or prefix imputation."),
    ("authchain_path/paired_family.csv", "paths", "paired_family.csv",
     "Eight matched TGN-minus-GRU family comparisons within fixture. Replays are not independent incidents."),
    ("lanl_historical/means.csv", "offline", "mentor/historical_benchmark.csv",
     "Five-seed means recalculated from archived metrics; not a new prediction rescore."),
    ("lanl_historical/per_seed.csv", "offline", "lanl_historical_per_seed.csv",
     "40 archived run metrics extracted at a fixed validation budget."),
    ("lanl_validation/tgn_feature_correction.csv", "offline", "mentor/paired_validation.csv",
     "AP recomputed on paired one-epoch validation predictions; no test set."),
    ("lanl_validation/tgn_rarity_fusion.csv", "offline", "mentor/matched_tgn_fusion.csv",
     "Matched rank-fusion comparison verified against retained five-seed evidence."),
    ("lanl_flow/verified_runs.csv", "offline", "mentor/focused_flow.csv",
     "Pinned run summaries and confusion arithmetic, not complete prediction rescoring."),
    ("lanl_flow/coverage.csv", "offline", "lanl_flow_coverage.csv",
     "Registered-versus-verified availability; unavailable is not zero."),
    ("lanl_flow/paired_hybrid.csv", "offline", "lanl_flow_paired_hybrid.csv",
     "Paired seed differences reconstructed from audited run summaries."),
    ("lanl_flow/matched_full.csv", "offline", "lanl_flow_matched_full.csv",
     "Full-cohort XGBoost/TGN fusion reconstructed; aligned logistic scores rescored."),
    ("lanl_flow/hosted_logistic_controls.csv", "controls", "comparison.csv",
     "Both logistic controls rescored on canonical keys; not replications across networks."),
    ("lanl_kev/validation_pilot.csv", "offline", "mentor/kev_annotation_proxy.csv",
     "Archived annotation-membership scores verified on 104 balanced validation rows."),
    ("lanl_kev/test_panel.csv", "offline", "kev_lanl_panel.csv",
     "AP rescored on the same 1,050 test-panel keys for all seven arms, without weights."),
    ("lanl_kev/frozen_queue.csv", "queue", "comparison.csv",
     "Within-queue AP for four rerankers; validation and test queues independently reconstructed from the frozen XGBoost gate."),
    ("external_synthetic/full_test.csv", "external", "comparison.csv",
     "All available registered arms in the pinned hosted release, rescored on 90,000 test rows."),
    ("external_synthetic/kev_uniform_panel.csv", "panel", "comparison.csv",
     "All 20 scores evaluated on identical label-blind sampled keys, 512 test rows; no operating point or full-test Kev AP."),
    ("external_synthetic/daily_ap.csv", "time", "daily_average_precision.csv",
     "AP recalculated within each of 15 natural days for four prespecified arms."),
    ("external_synthetic/paired_day_sensitivity.csv", "time", "paired_ap_sensitivity.csv",
     "Three paired contrasts across 500 day reweightings; not confidence intervals."),
    ("external_synthetic/day_draws.csv", "time", "whole_day_draws.csv",
     "Day multiplicities and AP recomputed from the same held-out synthetic predictions."),
    ("logistic_tgn_fusion/comparison.csv", "fusion", "comparison.csv",
     "Seven locked arms per domain, fitted and evaluated separately. Three raw score baselines and four prespecified logistic meta-heads."),
    ("logistic_tgn_fusion/contrasts.csv", "fusion", "contrasts.csv",
     "Two prespecified paired AP differences per domain; whole-day reweighting is descriptive, not a confidence interval."),
    ("logistic_tgn_fusion/day_contrasts.csv", "fusion", "day_contrasts.csv",
     "Paired differences by natural test day; days without annotation matches retain undefined AP."),
    ("logistic_tgn_fusion/coefficients.csv", "fusion", "coefficients.csv",
     "All prefix-only fitted input coefficients, scaling parameters, intercepts and denominators."),
]
GUIDE = ROOT / "scripts/assets/final_results_README.md"


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def load_pins():
    pins = {}
    for key, (name, expected) in PINS.items():
        path = ARCHIVE / name
        if sha(path) != expected:
            raise ValueError(f"archive reference hash mismatch: {path}")
        pins[key] = json.loads(path.read_bytes())
    return pins


def run_recipe(label, args):
    print(f"Recomputing {label} ...", flush=True)
    subprocess.run([sys.executable, "-B", *map(str, args)], cwd=ROOT, check=True,
                   env={**os.environ, "PYTHONIOENCODING": "utf-8"})


def verify_detailed_receipt(expected, actual):
    # Older research receipts include the original checkout prefix. Strip only that prefix;
    # retain the entire project-relative input name, all hashes and the non-path fields.
    def relative(name):
        normalized = "/" + name.replace("\\", "/")
        for root in ("results_final_delivery/", "results_tgn_jev_study/"):
            if "/" + root in normalized:
                return root + normalized.rsplit("/" + root, 1)[1]
        raise ValueError("unrecognized receipt input path")

    def stable(receipt):
        result = dict(receipt)
        if "input_file_hashes" in result:
            result["input_file_hashes"] = [
                {**entry, "file": relative(entry["file"])} for entry in result["input_file_hashes"]
            ]
        if "source_file_sha256" in result:
            result["source_file_sha256"] = sorted(
                (relative(name), digest) for name, digest in result["source_file_sha256"].items()
            )
        return result

    if stable(json.loads(actual.read_bytes())) != stable(expected):
        raise ValueError(f"recomputed source or output receipt differs: {actual.name}")


def build(out):
    dest = out.resolve()
    if os.path.lexists(out) or os.path.lexists(dest):
        raise FileExistsError(f"destination exists, refusing to overwrite: {out}")
    pins = load_pins()
    # Supports both the .cmd's direct-script invocation and python -m scripts...
    if __package__:
        from .final_result_figures import write_figures
    else:
        from final_result_figures import write_figures
    recipes = {
        "multisite": ["-m","scripts.multisite_publication"],
        "multisite_paths": ["-m","results_final_delivery.multisite_paths.audit","--decisions","results_final_delivery/multisite_eval_v1",
                           "--canonical","results_final_delivery/cloud/raw/prep/synthetic-auth"],
        "fresh": ["-m", "scripts.fresh_transfer_publication"],
        "shadow": ["-m", "scripts.shadow_publication"],
        "authchain": ["-m", "results_final_delivery.audit_scenario_holdouts"],
        "offline": ["-m", "results_final_delivery.rebuild_final_results"],
        "time": ["-m", "results_final_delivery.external_time_sensitivity"],
        "controls": ["results_final_delivery/cloud/audit_lanl.py"],
        "external": ["results_final_delivery/cloud/audit_external.py",
                     "--stages", "classical", "graph", "ablation", "attention"],
        "queue": ["results_final_delivery/lanl_kev_queue_v1/queue_audit.py", "rebuild"],
        "panel": ["results_final_delivery/cloud/external_cpu_panel/score_panel.py",
                  "--full-scorecard", "<fresh-external-scorecard>",
                  "--kev", "results_final_delivery/cloud/raw/cpu_panel_v2/kev_panel"],
        "fusion": ["-m", "results_final_delivery.logistic_tgn_fusion.experiment"],
        "paths": ["-m", "results_final_delivery.path_generalization.audit"],
    }
    # The two historical recipes deliberately permit only new children of ARCHIVE.
    # Raw scores and internal receipts stay in private scratch, not the delivered folder.
    with tempfile.TemporaryDirectory(dir=ARCHIVE, prefix=".presentation-audit-") as private:
        scratch = Path(private)
        for key, args in recipes.items():
            resolved = [scratch / "external" if a == "<fresh-external-scorecard>" else a for a in args]
            run_recipe(key, [*resolved, "--output" if key=="multisite_paths" else "--out", scratch / key])
            if key=="multisite_paths":
                verify_detailed_receipt(pins[key], scratch/key/"comparison-receipt.json")
            if key in {"external", "queue", "panel", "fusion", "paths", "shadow", "fresh", "multisite"}:
                verify_detailed_receipt(pins[key], scratch / key / "receipt.json")
            if key == "external":
                verify_detailed_receipt(pins["external_stages"], scratch / key / "cloud_audit.json")
        dest.parent.mkdir(parents=True, exist_ok=True)
        # Stage next to dest so publishing uses one same-filesystem directory rename.
        with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".presentation-stage-") as stage:
            public = Path(stage) / "release"
            public.mkdir()
            tables = {}
            for name, recipe, product, method in TABLES:
                source = scratch / recipe / product
                pin = pins[recipe]
                want = (pin["output_sha256"][product] if "output_sha256" in pin
                        else pin["comparison_sha256"])
                if sha(source) != want:
                    raise ValueError(f"recomputed table differs from pinned release: {name}")
                target = public / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)
                with target.open(newline="", encoding="utf-8") as stream:
                    rows = sum(1 for _ in csv.DictReader(stream))
                if not rows or sha(target) != want:
                    raise ValueError(f"empty or corrupt table: {name}")
                tables[name] = {"recipe": recipe, "product": product, "rows": rows,
                                "sha256": want, "method": method}
            manifest = {
                "schema": "presentation-result-tables/v4",
                "release_policy": "Fixed source snapshot; every listed table is mandatory.",
                "recipes": {key: {"reference": "results_final_delivery/" + PINS[key][0],
                                  "reference_sha256": PINS[key][1],
                                  "command_arguments": [*args, "--output" if key=="multisite_paths" else "--out", "<new-private-directory>"]}
                            for key, args in recipes.items()},
                "unavailable_external_full_test_primary_arms":
                    pins["external"]["missing_primary_arms"],
                "external_stage_receipt": {"reference": "results_final_delivery/" + PINS["external_stages"][0],
                                           "reference_sha256": PINS["external_stages"][1]},
                "panel_uses_fresh_external_scorecard": True,
                "tables": tables,
                "figures": write_figures(public),
            }
            (public / "README.md").write_bytes(GUIDE.read_text(encoding="utf-8").encode("utf-8"))
            (public / "provenance.json").write_bytes(
                (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8"))
            if os.path.lexists(dest):
                raise FileExistsError(f"destination exists, refusing to overwrite: {dest}")
            public.rename(dest)
    print(f"Verified {len(tables)} tables: {dest}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="Fresh presentation folder")
    try:
        build(parser.parse_args().out)
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
        print(f"Rebuild stopped: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
