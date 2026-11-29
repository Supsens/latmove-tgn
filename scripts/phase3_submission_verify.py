"""Verify binding of the deliverables to rebuilt results, portable QA and test run."""
import argparse
import json
import platform
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from scripts.phase3_handoff import ROOT, digest, PUBLISHED_MANIFEST, verify_results

RELEASE=ROOT/"delivery/phase3"


def junit(path):
    suites=ET.parse(path).getroot()
    suites=[suites] if suites.tag=="testsuite" else list(suites.iter("testsuite"))
    counts={k:sum(int(s.get(k,0)) for s in suites) for k in ("tests","failures","errors","skipped")}
    counts["passed"]=counts["tests"]-sum(counts[k] for k in ("errors","failures","skipped"))
    if counts["passed"]<=0 or counts["errors"] or counts["failures"]:
        raise ValueError(f"Full suite not green: {counts}")
    counts["seconds"]=round(sum(float(s.get("time",0)) for s in suites),3)
    counts["junit_xml_sha256"]=digest(path)
    return counts


def safe_names(names):
    seen=set()
    for name in names:
        if ("\\" in name or not name or name.startswith("/") or re.match(r"^[A-Za-z]:",name)
            or ".." in PurePosixPath(name).parts or name.lower() in seen):
            raise ValueError("Unsafe or colliding archive member: "+name)
        seen.add(name.lower())


def distinct(a,b):
    if a.resolve()==b.resolve() or a.samefile(b):
        raise ValueError("Published and independently rebuilt results must be in distinct directories")


def check(clean,report):
    import pymupdf
    def require(ok,msg):
        if not ok: raise ValueError(msg)
    root=RELEASE; rs=root/"results"
    counts=junit(report)
    require(counts["tests"]>=100,"A focused test file is not a full suite")
    n=verify_results(rs);verify_results(clean)
    distinct(clean,rs)
    require(digest(clean/"RESULTS-MANIFEST.json")==PUBLISHED_MANIFEST,"Wrong published release fingerprint")
    require((rs/"RESULTS-MANIFEST.json").read_bytes()==(clean/"RESULTS-MANIFEST.json").read_bytes(),
            "Two fresh research builds differ")
    load=lambda name: json.loads((root/name).read_bytes())
    pilot=load("pilot-verification.json")
    require(pilot["sha256"]==digest(root/"Tracepoint-Windows-x64.zip"),"QA not for shipped app")
    require(pilot["browser_qa"]["status"]=="verified" and not pilot["browser_qa"]["browser_errors"],"Browser QA failed")
    paper=load("paper-build-receipt.json")
    require(not paper["draft"] and all(digest(root/p)==h for p,h in paper["sha256"].items()),"Paper build differs")
    with pymupdf.open(root/"Tracepoint-Paper.pdf") as pdf:
        require(len(pdf)==paper["pages"] and len(pdf)>=15,"Paper page count")
        require("Temporal Graph Neural Networks" in pdf[0].get_text().replace("\n"," "),"Wrong manuscript title")
    copies={"evidence/phase3-path-comparison.csv":rs/"paths/comparison.csv",
        "evidence/phase3-path-waterfall.csv":rs/"paths/waterfall.csv",
        "evidence/phase3-path-tcp-beam-audit.json":rs/"paths/tcp_beam_audit.json",
        "evidence/phase3-prefix-comparison.csv":rs/"prefix_ablation/comparison.csv",
        "evidence/phase3-prefix-family-counts.csv":rs/"prefix_ablation/family_counts.csv",
        "evidence/phase3-prefix-receipt.json":rs/"prefix_ablation/receipt.json",
        "evidence/pilot-verification.json":root/"pilot-verification.json"}
    with ZipFile(root/"Tracepoint-LaTeX-Source.zip") as z:
        safe_names(z.namelist());require("main.tex" in z.namelist(),"Missing manuscript")
        for member,path in copies.items():
            require(z.read(member)==path.read_bytes(),"Stale paper evidence: "+member)
    with ZipFile(root/"Tracepoint-Windows-x64.zip") as z:
        safe_names(z.namelist());require({"OPEN-PILOT.cmd","OPEN-TRACEPOINT.cmd","engine/python.exe"}<=set(z.namelist()),"Missing offline launcher")
        require(not any(PurePosixPath(k).suffix.lower() in {".sqlite",".sqlite3",".pcap",".pcapng"} for k in z.namelist()),"Unexpected captured data in app")
    with ZipFile(root/"Tracepoint-Synthetic-Replication.zip") as z:
        safe_names(z.namelist());require("replicate.py" in z.namelist(),"Missing synthetic replication")
        with TemporaryDirectory(dir=ROOT/".build",prefix="phase3-verify-capsule-") as td:
            extracted=Path(td);z.extractall(extracted)
            subprocess.run([sys.executable,"-I","-B","replicate.py","--out","verified"],cwd=td,check=True)
            capsule=json.loads((extracted/"verified/verification.json").read_bytes())
            capseal=capsule["prediction_and_queue_before_target_join_sha256"]
            require(capseal==json.loads((rs/"prefix_ablation/receipt.json").read_bytes())["prediction_and_queue_before_target_join_sha256"],"Synthetic fit not reproduced")
    spool=load("spool-load-verification.json")
    require(spool["events"]==spool["rows_seen"]==spool["unique_events_after_restart"]==18000,"Drill reconciliation")
    require(spool["pilot_module_sha256"]==digest(ROOT/"scripts/tracepoint_pilot.py"),"Code differs from intake drill")
    require(spool["duplicates"]==spool["rejects"]==spool["conflicts"]==0,"Unexpected drill dispositions")
    return dict(schema="tracepoint-project-submission/1",verified_on_local_date="2026-11-25",os=platform.platform(),
        full_suite=counts,independent_results_builds=2,matching_result_companions=n,
        research_manifest_sha256=digest(rs/"RESULTS-MANIFEST.json"),matching_paper_evidence_files=len(copies),
        manuscript_pages=paper["pages"],portable_hashes_checked=pilot["files_verified"],
        spool_backlog_reconciled=spool["unique_events_after_restart"],
        capsule_extracted_refit_sha256=capseal,
        clean_extract_receipts={"Windows app":digest(root/"pilot-verification.json"),"LaTeX":digest(root/"paper-build-receipt.json")},
        verification_scope="Separate clean Windows and paper builds recorded by their artifact-bound receipts; here additionally re-fit the sealed capsule on extraction and compared complete manifests in two distinct rebuilt results trees.",
        limits=["No prospective field pilot","No new independent whole-site replication","Test skips are not passes","Accelerated spool drain is not a paced 30-minute latency study"])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--clean-results",type=Path,required=True);p.add_argument("--junit",type=Path,required=True)
    args=p.parse_args();data=check(args.clean_results,args.junit)
    (RELEASE/"verification.json").write_bytes((json.dumps(data,indent=2,sort_keys=True)+"\n").encode())
    paths=sorted(p for p in RELEASE.rglob("*") if p.is_file() and p.name!="SHA256SUMS.txt")
    (RELEASE/"SHA256SUMS.txt").write_bytes("".join(f"{digest(p)}  {p.relative_to(RELEASE).as_posix()}\n" for p in paths).encode())
    print(json.dumps(data,indent=2))
