"""Inventory public local artifacts without fitting or research regeneration."""

import argparse
import hashlib
import json
import subprocess
from collections import Counter
from pathlib import Path

from cloud.phase2.identity import ABLATIONS

HISTORICAL_MODELS = (
    "tgn_attn", "gru", "tgn", "star_tgn", "star_tgn_v2", "graphsage", "official_tgn",
    "rarity", "isolation_forest", "xgboost_supervised", "tgn_gru_mean", "star_tgn_hybrid",
    "star_tgn_hybrid_no_risk", "star_tgn_hybrid_no_path", "star_tgn_hybrid_no_sequence",
)


def inventory(root: Path):
    datasets = [("004-synthetic", f"background-{day}-{technique}")
                for day in (20261106, 20261107)
                for technique in ("DCOM", "PassTheHash", "SSH", "WMI")]
    datasets += [("006-train-auth", "lanl-auth"), ("007-train-flow", "lanl-flow")]
    rows = []
    for job, dataset in datasets:
        for model in HISTORICAL_MODELS:
            for seed in range(42, 47):
                path = root / job / dataset / "runs" / f"{model}-s{seed}"
                marker = path / "complete.json"
                row = {"set": "historical-v3", "job": job, "dataset": dataset,
                       "model": model, "seed": seed, "state": "pending",
                       "paper_eligible": False, "reason": "not present in inspected local mirror"}
                if marker.exists():
                    try:
                        hashes = json.loads(marker.read_text())["artifact_hashes"]
                        names = ("manifest.json", "scores.parquet", "validation_scores.parquet")
                        for name in names:
                            actual = hashlib.sha256((path / name).read_bytes()).hexdigest()
                            if actual != hashes[name]:
                                raise ValueError(f"hash mismatch: {name}")
                        row.update(state="complete", reason=(
                            "public prediction hashes verified; training provenance pending"))
                    except (ValueError, KeyError, OSError) as error:
                        row.update(state="invalid", reason=str(error))
                elif (path / "checkpoint").exists():
                    row.update(state="interrupted", reason="checkpoint present without completion")
                rows.append(row)
    rows += [{"set": "phase2-canonical-v1", "dataset": "lanl-auth", "model": model,
              "seed": seed, "state": "pending", "paper_eligible": False,
              "reason": "new source-isolated run; cloud budget/provenance gate pending"}
             for model in ABLATIONS for seed in range(42, 47)]
    return {"scope": "local mirror, not authoritative S3 status", "expected_count": len(rows),
            "counts": dict(Counter(r["state"] for r in rows)), "runs": rows}


def reconcile_s3(result, bucket, prefix):
    response = subprocess.run([
        "aws", "s3api", "list-objects-v2", "--bucket", bucket, "--prefix", prefix,
        "--region", "us-east-1", "--output", "json", "--no-cli-pager",
    ], check=True, capture_output=True, text=True)
    objects = {item["Key"]: item for item in json.loads(response.stdout).get("Contents", [])}
    markers = [item for key, item in objects.items() if key.endswith("/complete.json")]
    analysis = objects.get(prefix + "008-analysis/analysis_manifest.json")
    later = [item for item in markers if analysis and
             item["LastModified"] > analysis["LastModified"]]
    for row in result["runs"]:
        if row["set"] != "historical-v3":
            continue
        key = (f"{prefix}{row['job']}/{row['dataset']}/runs/"
               f"{row['model']}-s{row['seed']}/complete.json")
        if key in objects:
            row["s3_marker"] = objects[key]
            if row["state"] == "pending":
                row.update(state="complete", reason=(
                    "S3 completion marker present; public files not mirrored/verified locally; "
                    "training provenance pending"))
        elif row["state"] == "pending":
            row["reason"] = "no completed S3 run; cloud resume/provenance/budget audit pending"
    result.update(scope=f"S3 listing plus local public hash checks: s3://{bucket}/{prefix}",
                  counts=dict(Counter(row["state"] for row in result["runs"])),
                  s3_marker_count=len(markers), analysis_object=analysis,
                  markers_newer_than_analysis=later)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--s3-bucket")
    parser.add_argument("--s3-prefix", default="latmove/star-v3-20261106/results/")
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    result = inventory(args.root)
    if args.s3_bucket:
        result = reconcile_s3(result, args.s3_bucket, args.s3_prefix)
    args.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
