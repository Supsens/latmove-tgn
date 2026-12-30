"""Verify the extracted Windows replay launcher against independent native research inference."""
import argparse
from collections import defaultdict
import csv
import hashlib
import io
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import polars as pl
import torch

from latmove_tgn.phase3 import candidates as c
from scripts import continuity_lanl as lanl
from scripts import continuity_model as cm
from scripts import multisite_training as fit


def inputs():
    fixture=cm.original.ROOT/"data/scenarios/authchain-v2/authchain.csv"
    with fixture.open(encoding="utf8") as stream:
        rows=[{**{k:r[k] for k in cm.FIELDS},"timestamp":int(r["timestamp"]),"success":r["success"]=="1"}
              for r in csv.DictReader(stream) if int(r["timestamp"])>=147600]
    yield "authchain-v2",rows
    with ZipFile(lanl.ARCHIVE) as archive:
        raw=archive.read("dataset/test.parquet")
    if lanl.digest(raw)!=lanl.TEST_SHA:
        raise ValueError("Unexpected LANL file")
    frame=pl.read_parquet(io.BytesIO(raw),columns=list(cm.FIELDS))
    yield "lanl",frame.filter(pl.col("timestamp")//c.SHIFT==lanl.START//c.SHIFT).with_columns(
        pl.col("event_id").cast(pl.String)).to_dicts()


def verify(package):
    torch.set_num_threads(2)
    models,vocab,_=fit.restore(fit.OUT/"multi_source")
    heads=cm.load_heads()
    results=[]
    engine=package.resolve()/"engine/python.exe"
    info=json.loads(subprocess.check_output([str(engine),"-B","-c",
        "import importlib.util,json,sys,torch; print(json.dumps([sys.flags.isolated,torch.__version__,importlib.util.find_spec('xgboost') is None]))"],cwd=package))
    if not info[0] or not info[2] or not info[1].endswith("+cpu"):
        raise ValueError("Verification requires the isolated embedded CPU-only interpreter without xgboost")
    with TemporaryDirectory() as temp:
        for site,rows in inputs():
            src=Path(temp)/f"{site}.jsonl"
            src.write_text("".join(json.dumps(r)+"\n" for r in rows),encoding="utf8")
            verified=json.loads(subprocess.check_output([str(engine),"-B","-m","scripts.continuity_replay",
                              str(src),"--site",site,"--budget","50"],cwd=package))
            if len(verified["shifts"])!=1:
                raise ValueError("Expected one shift")
            shift=verified["shifts"][0]
            edges,paths,matrices,_=cm.prepare(rows,site,c.Policy(max_hops=2),models,vocab)
            scores=cm.score_heads(heads,matrices)
            signatures={}
            for arm in cm.ARM_NAMES:
                native=c.rank_candidates(edges,paths,scores[arm],[shift["start"]],50)
                stored=shift["arms"][arm]
                expected=[(r.rank,r.path.candidate_id,r.score) for r in native.ranked if r.reviewed]
                actual=[(r["rank"],r["candidate_id"],r["score"]) for r in stored["cases"]]
                if expected!=actual or stored["workload"]!=native.workload[0]:
                    raise ValueError(f"Embedded scores/ranks/workload differ for {site}/{arm}")
                signatures[arm]=hashlib.sha256(json.dumps(actual).encode()).hexdigest()
            results.append(dict(site=site,events=len(rows),candidates=len(paths),budget=50,
                                exact_scores_and_ranked_identities_sha256=signatures))
    return dict(isolated=bool(info[0]),torch=info[1],xgboost_absent=info[2],results=results)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package",type=Path)
    parser.add_argument("--out",type=Path)
    args=parser.parse_args()
    output=json.dumps(verify(args.package),indent=2,sort_keys=True)+"\n"
    if args.out:
        args.out.write_text(output,encoding="utf8")
    print(output)
