"""Verify every release member, its isolated Python runtime, and the actual browser workflow."""

import argparse
import csv
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


def verify_observed_release(unpacked, env):
    capture = unpacked / "evidence/capture-confirm"
    if not capture.is_dir():
        return {}
    ledger = unpacked / "evidence/study-confirm"
    with tempfile.TemporaryDirectory() as scratch:
        out = Path(scratch) / "review"
        launcher = ["cmd.exe", "/d", "/c", "SCORE-PATHS.cmd"]
        events = str(capture / "passive.jsonl")
        for args in (["score", events, str(out), "--calibrated"], ["evaluate", events, str(capture), str(out)]):
            subprocess.run(launcher + args, check=True, cwd=unpacked, env=env, timeout=180)
        for name in ("comparison.csv", "paired.csv", "identity.csv", "misses.csv", "blocks.csv"):
            if (out / name).read_bytes() != (ledger / name).read_bytes():
                raise ValueError(f"Isolated confirmation evaluation differs for {name}")
        for name in ("queues.csv", "candidates.csv"):
            with (out / name).open(newline="") as actual, (ledger / name).open(newline="") as reference:
                for a, b in zip(csv.DictReader(actual), csv.DictReader(reference), strict=True):
                    for score in ("model_score", "frozen_score"):
                        x, y = a.pop(score), b.pop(score)
                        if x != y and (not x or not y or not math.isclose(float(x), float(y), rel_tol=1e-12, abs_tol=1e-12)):
                            raise ValueError(f"Isolated score differs in {name}")
                    if a != b:
                        raise ValueError(f"Isolated rank or candidate differs in {name}")
    return {"observed_confirmation": "All candidates, ranks, annotator joins, per-block results and identity strata verified"}


def verify_shadow_summary(summary, *, metadata_sha, weights_sha):
    expected = dict(events=96, timestamp_groups=34, flags=0,
                    model_metadata_sha256=metadata_sha, model_sha256=weights_sha,
                    model_origin="pinned release", state_initialization="cold",
                    purpose="historical LANL training-slice replay; not incident validation",
                    threshold=.7659397125244141, threshold_semantics="inclusive",
                    demo_sha256_lf="13ccf5d3e78fa4b02f677b9f9ed11c1bc9bf811a7cb2439bf631eb0158a14f82")
    if any(summary.get(k) != v for k, v in expected.items()):
        raise ValueError("Portable shadow replay did not reproduce the canonical result")


def verify_journal(unpacked, runtime, env, external_inputs, windows_cache):
    journal = unpacked / "delivery/journal/Tracepoint-Paths.html"
    if not journal.is_file():
        return {}
    release = ROOT / "delivery/journal/Tracepoint-Paths.html"
    if journal.read_bytes() != release.read_bytes():
        raise ValueError("Extracted journal viewer differs from standalone release")
    subprocess.run(["node", "scripts/verify_observed_view.cjs", str(journal)],
                   cwd=ROOT, env=env, check=True, timeout=180)

    def run(module, *args, timeout=300):
        return subprocess.check_output([runtime, "-B", "-m", module, *args], text=True,
                                       cwd=unpacked, env=env, timeout=timeout)

    studies = unpacked / "research"
    replication = studies / "journal_replication"
    message = run("research.journal_replication.verify_recording", replication / "recording.zip",
                  replication / "results").strip()
    review = studies / "journal_review_policy"
    if json.loads(run("research.journal_review_policy.evaluate")) != json.loads((review / "results.json").read_bytes()):
        raise ValueError("Review-policy evaluation differs from archived results")
    result = {"journal_http_route_matches_release": True, "journal_viewer_sha256":
              hashlib.sha256(journal.read_bytes()).hexdigest(),
              "journal_offline_viewer": "Desktop and narrow Chromium, offline, including receipt IDs, study panels and imported queue",
              "journal_recording_verification": message, "review_policy_verified": True}
    capture = unpacked / "evidence/capture-confirm"
    with tempfile.TemporaryDirectory() as scratch:
        output = Path(scratch) / "gap"
        launcher = ["cmd.exe", "/d", "/c", "SCORE-PATHS.cmd"]
        events = str(capture / "passive.jsonl")
        for args in (["score", events, str(output), "--calibrated", "--shortest-gap"],
                     ["evaluate", events, str(capture), str(output)]):
            subprocess.run(launcher + args, check=True, cwd=unpacked, env=env, timeout=180,
                           stdout=subprocess.DEVNULL)
        with (output / "blocks.csv").open(newline="") as blocks:
            rows = [r for r in csv.DictReader(blocks) if r["arm"] == "shortest_gap" and r["budget"] == "5"]
        rows.sort(key=lambda r:int(r["block_id"]))
        expected = json.loads((review / "results.json").read_bytes())["policies"]["shortest_gap"]["1"]
        if [int(r["hits"]) for r in rows] != expected["block_hits"] or sum(int(r["reviews"]) for r in rows) != expected["reviews"]:
            raise ValueError("Shortest-gap score/evaluate differs from occurrence-level audit")
        result["shortest_gap_at_five"] = {"hits": expected["hits"], "reviews": expected["reviews"], "blocks": len(rows)}
    if windows_cache:
        with tempfile.TemporaryDirectory() as scratch:
            run("research.journal_windows_transfer.audit", "--out", scratch, "--cache", windows_cache)
            for name in ("captures.csv", "correlations.csv", "sources.json"):
                if (Path(scratch)/name).read_bytes() != (studies/"journal_windows_transfer"/name).read_bytes():
                    raise ValueError("External Windows audit differs: " + name)
        result["windows_external_audit"] = "Both pinned archives reproduced all published aggregates and source receipts"
    if external_inputs:
        external = studies / "journal_external"
        for prefix in ("alibaba_first_mib.bin", "alibaba_12_first_mib.bin"):
            shutil.copyfile(external_inputs / prefix, external / prefix)
        for task, name in (("discovery", "alibaba_rpc"), ("followup", "alibaba_followup"), ("attrition", "alibaba_attrition")):
            observed = json.loads(run("scripts.journal_rpc", task, timeout=600))
            expected = json.loads((external / (name+".json")).read_bytes())
            if observed != expected:
                raise ValueError("External RPC replay differs: " + task)
        result["rpc_external_replay"] = "Both pinned prefixes reproduced discovery, follow-up and stage-loss JSON"
    return result


def main(archive=None, receipt_path=None, external_inputs=None, windows_cache=None):
    archive = archive or ROOT / "delivery/Tracepoint-Windows-x64.zip"
    receipt_path = receipt_path or archive.parent / "prototype-verification.json"
    work = ROOT / ".build"
    work.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="tp-pack-", dir=work, ignore_cleanup_errors=True) as t:
        unpacked = Path(t)
        with ZipFile(archive) as package:
            manifest = json.loads(package.read("RELEASE-MANIFEST.json"))
            files = manifest["sha256"]
            # Compare actual packaged application bytes with the release build input.
            if __package__:
                from .build_offline_tracepoint import application_files
            else:
                from build_offline_tracepoint import application_files
            for name, source in application_files(ROOT):
                if hashlib.sha256(source.read_bytes()).hexdigest() != files.get(name):
                    raise ValueError("Packaged application differs from source: " + name)
            if "delivery/journal/Tracepoint-Paths.html" in files:
                from scripts.package_journal_prototype import files as journal_files
                for name, source in journal_files():
                    if hashlib.sha256(source.read_bytes()).hexdigest() != files.get(name):
                        raise ValueError("Packaged journal evidence differs from source: " + name)
            if len(files) + 1 != len(package.infolist()) or set(files) != (
                    set(package.namelist()) - {"RELEASE-MANIFEST.json"}):
                raise ValueError("Release inventory mismatch")
            for name, expected in files.items():
                rel = Path(name)
                if not (unpacked / rel).resolve().is_relative_to(unpacked) or rel.is_absolute():
                    raise ValueError("Not a release-relative path")
                with package.open(name) as member:
                    if hashlib.file_digest(member, "sha256").hexdigest() != expected:
                        raise ValueError("Release hash mismatch: " + name)
            package.extractall(unpacked)
        runtime = unpacked / "engine/python.exe"
        probe = """
import json, pathlib, sys
import sqlite3, fastapi, polars, torch, uvicorn, yaml
from scripts.tracepoint import ROOT
from latmove_tgn.streaming.engine import StreamEngine
from shadow_runtime.network import load_detector
assert sys.flags.isolated and all(pathlib.Path(p).resolve().is_relative_to(ROOT) for p in sys.path)
assert torch.version.cuda is None
assert polars.__version__ == "1.43.2"
assert not any((ROOT/n).exists() for n in ('results','results_final_delivery','paper','data','.venv','runtime'))
print(json.dumps(dict(python=sys.version.split()[0],torch=torch.__version__,sqlite=sqlite3.sqlite_version,polars=polars.__version__)))
"""
        clean = dict(os.environ, PYTHONPATH="X:/nonexistent-checkout-on-purpose")
        output = subprocess.check_output([runtime, "-B", "-c", probe], text=True,
                                         cwd=unpacked, env=clean, timeout=90)
        demo = subprocess.check_output(["cmd.exe", "/d", "/c", "OPEN-SHADOW.cmd"], text=True,
                                       cwd=unpacked, env=clean, timeout=90)
        shadow = json.loads(demo)
        verify_shadow_summary(shadow, metadata_sha=files["artifacts/shadow/model/model.json"],
                              weights_sha=files["artifacts/shadow/model/weights.npz"])
        if (unpacked / "runtime").exists() or list(unpacked.rglob("*.sqlite*")):
            raise ValueError("Shadow replay wrote a case database or runtime directory")
        if (unpacked / "delivery/journal/Tracepoint-Paths.html").is_file():
            clean["TRACEPOINT_QA_JOURNAL"] = str(ROOT / "delivery/journal/Tracepoint-Paths.html")
            clean["TRACEPOINT_QA_OUTPUT"] = str(work / "journal-workstation-browser")
        subprocess.run(["node", "scripts/verify_tracepoint_browser.cjs"], cwd=ROOT, check=True,
                       env=dict(clean, TRACEPOINT_QA_PACKAGE=str(unpacked)), timeout=240)
        observed = verify_observed_release(unpacked, clean)
        journal = verify_journal(unpacked, runtime, clean, external_inputs, windows_cache)
        with archive.open("rb") as handle:
            digest = hashlib.file_digest(handle, "sha256").hexdigest()
        receipt = {"artifact": archive.name, "sha256": digest, "bytes": archive.stat().st_size,
                   "files_verified": len(files), "embedded_runtime": json.loads(output),
                   "platform_verified": sys.platform, "external_python_path": "excluded",
                   "browser_flow": "desktop and mobile, import, review, persistence and export",
                   "shadow_demo": shadow, "shadow_case_store_writes": 0,
                   "status": "verified", **observed, **journal}
        receipt_path.write_text(
            json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--receipt", type=Path)
    parser.add_argument("--external-inputs", type=Path, help="Local pinned RPC inputs for optional offline journal replays")
    parser.add_argument("--windows-cache", type=Path, help="Local original Windows archives named <capture ID>.zip")
    args=parser.parse_args()
    main(args.archive, args.receipt, args.external_inputs and args.external_inputs.resolve(),
         args.windows_cache and args.windows_cache.resolve())
