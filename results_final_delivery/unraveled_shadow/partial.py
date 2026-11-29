"""Freeze the 10-source evaluated subset using only private normalized, verified artifacts."""
import json
from pathlib import Path

import polars as pl

from .adapter import PRIVATE, digest

OUTPUT=PRIVATE.parent/"partial-standard-v1"
PINNED_ORIGINAL="6114069eaf858c9fa0f9820aedba415d6c6a18ec05495ccbca95737b44a47a95"


def prepare_partial():
    original=PRIVATE.parent
    raw=(original/"intake.json").read_bytes()
    if digest(raw)!=PINNED_ORIGINAL:
        raise ValueError("original all-file manifest digest differs")
    old=json.loads(raw)
    parquet=original/"events.parquet"
    if digest(parquet.read_bytes())!=old["normalized_parquet_sha256"]:
        raise ValueError("original normalized input changed")
    frame=pl.read_parquet(parquet)
    keep=[c for c in old["cohorts"] if c["cohort"].startswith("SSH") or c["cohort"]=="Windows-12"]
    exclude=[c for c in old["cohorts"] if c not in keep]
    included=[f for c in keep for f in c["files"]]
    excluded=[dict(cohort=c["cohort"],status="not_evaluated_inline_annotation_requires_reprocessing",
        files=[{k:v for k,v in f.items() if k not in {"eligible_pre_dedup","eligible_positives_pre_dedup"}} for f in c["files"]])
        for c in exclude]
    if len(included)!=10 or sum(len(c["files"]) for c in excluded)!=4:
        raise ValueError("partial file inventory differs from approved 10-of-14 scope")
    frame=frame.filter(pl.col("cohort").is_in([c["cohort"] for c in keep])).with_columns(
        pl.when(pl.col("cohort").str.starts_with("SSH")).then(pl.lit("explicit_address"))
        .when(pl.col("source_host")==pl.col("destination_host")).then(pl.lit("resolved_local"))
        .otherwise(pl.lit("windows_source_kind_not_retained")).alias("source_evidence"))
    if frame.height!=sum(c["events"] for c in keep):
        raise ValueError("partial ledger size mismatch")
    for c in keep:
        x=frame.filter(pl.col("cohort")==c["cohort"])
        c["token_unequal_positives"]=c.pop("nonloop_positives")
        c["confirmed_nonloop_positives"]=x.filter(
            (pl.col("source_evidence")=="explicit_address") & (pl.col("source_host")!=pl.col("destination_host")))["label"].sum()
    OUTPUT.mkdir(parents=True,exist_ok=False)
    dest=OUTPUT/"events.parquet"
    frame.write_parquet(dest)
    summary=dict(source=old["source"],commit=old["commit"],release_scope="partial_10_of_14_source_files",
        all_files_initially_git_verified=True,full_inventory_files=14,included_files=len(included),
        included_capture_hosts=len(keep),excluded_capture_hosts=excluded,
        reason="Four Windows files store publisher labels inside quoted messages. Publisher HTTP 429 blocked corrected reprocessing; scope not selected by scores.",
        original_full_inventory_receipt_sha256=PINNED_ORIGINAL,cohorts=keep,
        normalized_parquet_sha256=digest(dest.read_bytes()),total_events=frame.height,
        positives=int(frame["label"].sum()))
    (OUTPUT/"intake.json").write_text(json.dumps(summary,indent=2)+"\n",encoding="utf8")
    print("Frozen 10/14 intake:",digest((OUTPUT/"intake.json").read_bytes()))


if __name__=="__main__":
    prepare_partial()
