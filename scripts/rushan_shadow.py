"""Evaluate five LANL-frozen methods on an independent publisher's five static scenarios."""
import argparse
import csv
import hashlib
import io
import json
from datetime import datetime
from pathlib import Path
from urllib.request import urlopen

import polars as pl
import torch

from scripts.frozen_shadow_models import checked_source, ranks, score_frame
from scripts.shadow_publication import ARMS, digest, measures

REV = 'c61909095db9d8dca7bb09157cccfc170e86f2fb'
BASE = 'https://raw.githubusercontent.com/rushan-2024/AI-Driven_Network_Traffic_Analysis_and_Intrusion_Detection_System/'
CASES = {'scenario1_benign':'760e4ca8dac0896f8a61f6bcf96b9f714d2df61b',
         'scenario2_port_scan':'450aea7b2b20c081e084769c3cfe52473006fdb6',
         'scenario3_dos':'fc0845c0c50bcef34d27d0e6150c8d1d084e78b4',
         'scenario4_auth_failures':'d8bc7262a293f2586c3873e6bc6895e01131e078',
         'scenario5_ambiguous':'f2195a13c6e1e20474bc0af9554baaa2ec030f9d'}


def gitblob(b):
    return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\x00'+b).hexdigest()


def decode_capture(data, expected):
    if gitblob(data) != expected:
        raise ValueError("Static source identity mismatch")
    rows = list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"))))
    rows.sort(key=lambda r: datetime.fromisoformat(r["timestamp"]))
    def alias(x):
        if not x.strip():
            raise ValueError("Missing endpoint")
        return hashlib.sha256(x.encode()).hexdigest()
    truth = [{"malicious":1,"benign":0}[r["label"]] for r in rows]
    return pl.DataFrame({
        "timestamp":[int(datetime.fromisoformat(r["timestamp"]).timestamp()) for r in rows],
        "source_host":[alias(r["src_ip"]) for r in rows],
        "destination_host":[alias(r["dst_ip"]) for r in rows],
        "authentication_type":[r["service"] for r in rows],
        "logon_type":["Network"]*len(rows),
        "success":[{"success":True,"failure":False}[r["outcome"]] for r in rows],
    }), truth


def summaries(frame):
    rules = checked_source()
    out = []
    for case in [*CASES, "pooled"]:
        f = frame if case == "pooled" else frame.filter(pl.col("cohort")==case)
        rows = {}
        for arm in ARMS:
            rule = rules[arm]
            m = measures(f["label"].to_numpy(),f[arm].to_numpy(),rule["threshold"],rule["threshold_semantics"])
            if m["positives"] in (0,m["events"]):
                m["average_precision"] = None
            rows[arm] = m
        pos = ranks({a:v["average_precision"] for a,v in rows.items()})
        out.extend({"cohort":case,"arm":a,"rank":pos[a],**v} for a,v in rows.items())
    return out


def run(out):
    if out.exists():
        raise FileExistsError(out)
    torch.set_num_threads(2)
    pred, sources = [], {}
    for case, expected in CASES.items():
        url = BASE+REV+"/data/samples/"+case+"_auth.csv"
        with urlopen(url,timeout=45) as r:
            data = r.read(50000)
        f,y = decode_capture(data,expected)
        s,_ = score_frame(f)
        pred.append(pl.DataFrame({"cohort":[case]*len(y),"row":range(len(y)),"label":y,**s}))
        sources[case] = {"git_blob":expected,"sha256":hashlib.sha256(data).hexdigest(),"url":url}
    ledger = pl.concat(pred)
    rows = summaries(ledger)
    out.mkdir(parents=True,exist_ok=False)
    ledger.write_parquet(out/"predictions.parquet")
    with (out/"comparison.csv").open("w",encoding="utf-8",newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=rows[0],lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    record = {"source_commit":REV,"files":sources,"reset":"Cold state per scenario; no target training.",
              "label":"Publisher malicious/benign authentication; generated, not field path labels.",
              "mapping":"All auth rows. Actual service as authentication_type; Network logon; whole UTC seconds. Login outcome is an observation. No attack type or username as model input.",
              "outputs":{k:digest(out/k) for k in ("predictions.parquet","comparison.csv")}}
    (out/"receipt.json").write_text(json.dumps(record,indent=2,sort_keys=True),encoding="utf-8")
    for r in rows:
        if r["cohort"]=="pooled":
            print(r["arm"],r["rank"],r["average_precision"],r["events"],r["positives"],r["alerts"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    run(p.parse_args().out)
