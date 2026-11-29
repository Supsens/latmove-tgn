"""Regenerate the source eligibility ledger. --check-online verifies two static
publisher archives by hash in memory. Never executes downloaded content or SQL."""
import argparse
import csv
import gzip
import hashlib
import json
import re
import urllib.request
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
REGISTER=ROOT/"configs/phase3/msas-screen.json"


def inspect_table(raw):
    lines=gzip.decompress(raw).decode("utf-8").splitlines()
    columns=[m.group(1) for s in lines if (m:=re.match(r"^\s+`(\w+)`\s+",s))]
    return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),
                insert_rows=sum(s.startswith("INSERT INTO ") for s in lines)), columns


def verify_online():
    spec=json.loads(REGISTER.read_bytes())
    for name,expected in spec["sources"].items():
        url="https://raw.githubusercontent.com/zisenXu/MuSAR/"+spec["revision"]+"/preprocess_data/msas/"+name
        with urllib.request.urlopen(url,timeout=20) as response:
            raw=response.read(expected["bytes"]+1)
        if len(raw)!=expected["bytes"] or hashlib.sha256(raw).hexdigest()!=expected["sha256"]:
            raise ValueError("Static publisher archive changed: "+name)
        meta,columns=inspect_table(raw)
        if meta!=expected or columns!=spec["columns"]:
            raise ValueError(f"Publisher schema/row count changed: {name}: {columns}")
        print(name,meta["insert_rows"],"alert rows, digest and schema verified")


def rows():
    m=json.loads(REGISTER.read_bytes())
    n=json.loads((ROOT/"data/external/blind_public/label_inventory.json").read_bytes())
    g=json.loads((ROOT/"data/external/blind_greg/eligibility.json").read_bytes())["totals"]
    assert n["has_directed_host_pairs"] is False and n["success_logon_ids"]==0
    assert g["strictly_later_direction_compatible_pairs"]==0
    return [
        ("LANL","external enterprise research capture","training/evaluation by historical protocol","Red-team event annotations are not an exhaustive path register.","https://doi.org/10.17021/1179829"),
        ("Second training publisher","public synthetic authentication","event training","Supports cross-source event training; not a real second enterprise.","results_final_delivery/multisite_fit_v1/freeze.json"),
        ("PicoDomain","single published controlled range","previously evaluated / retrospective path diagnostics","One operator-described route; no event-ID truth. Authentication and transport assessed separately.","https://github.com/iHeartGraph/PicoDomain/tree/4581111701c78bdad42275b1b37e4e0a45ef368f"),
        ("AuthChain 2026/2027","project-generated controls","path-head development / reused held-out synthetic regression","Exact IDs; labels for four families absent from path-head training. Same generator is not independent replication.","configs/phase3/prefix-study.json"),
        ("NRC LMDG","published Windows labels","screened; not admitted as confirmed auth-path truth",f"{n['labeled_rows']} rows in {n['step_files']} step files; no labeled 4624 or directed host pairs in inspected labels.",n["source"]),
        ("SIM001","external simulated campaign","screened; not admitted as an ordered auth path",f"{g['source_rows']} records; {g['successful_4624_rows']} labeled successful logon rows; no later direction-compatible pair in screened campaign.","data/external/blind_greg/eligibility.json"),
        ("MuSAR / MSAS","published alert-connection extracts","related work; not admitted as confirmed auth paths",f"{sum(a['insert_rows'] for a in m['sources'].values())} alert records across two tables; {m['decision']}","https://github.com/zisenXu/MuSAR/tree/"+m["revision"]),
        ("OpTC / Larroche","published flow labeling study","separate flow endpoint; not evaluated here","Network connection is not confirmed authenticated access.","https://arxiv.org/abs/2607.29390"),
        ("AVIATOR","public repository catalog","metadata screened only; not tested","No individual hop records adjudicated for this release; do not claim efficacy.","https://radar.kit.edu/radar/en/dataset/8s5b0u5yqgfs2y0d"),
        ("Prospective field pilot","no partner data received","not performed","No customer data, independent respondent adjudication or production validation.","not applicable")]


def publish(out):
    out.mkdir(parents=True,exist_ok=True)
    with (out/"source_eligibility.csv").open("w",encoding="utf-8",newline="") as f:
        w=csv.writer(f,lineterminator="\n");w.writerow(("source","kind","permitted_role","reason","provenance"));w.writerows(rows())
    (out/"msas_screen.json").write_bytes(REGISTER.read_bytes())


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--check-online",action="store_true");p.add_argument("--out",type=Path)
    args=p.parse_args()
    if args.check_online: verify_online()
    if args.out: publish(args.out)
