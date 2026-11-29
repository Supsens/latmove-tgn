"""Offline mentor replay: compare frozen decisions and inspect earlier observed hops."""
import argparse
import json
from pathlib import Path

import torch
import polars as pl
from scripts import multisite_training as model
from scripts import tracepoint_shadow_score as intake
from results_final_delivery.supervised_temporal_shadow.network import sha

RELEASE="61ed65f59b8a96d175aca155b429e73a66fa870914c375e9e78e902c922a21a3"
SHOW=("tgnn","history_xgb","tgnn_xgb_stack")


def observed_predecessors(frame,ids,i):
    t=frame["timestamp"].to_list(); src=frame["source_host"].to_list(); dst=frame["destination_host"].to_list()
    result=[]
    for j in range(i-1,-1,-1):
        dt=t[i]-t[j]
        if dt>3600: break
        if dt<=0 or dst[j]!=src[i] or len({src[j],src[i],dst[i]})!=3: continue
        result.append({"event_id":ids[j],"seconds_before":dt,"from":src[j],"to":dst[j]})
        if len(result)==3: break
    return result


def archived_case():
    seed=model.ROOT/"demo/ops-data/seed.json"
    if sha(seed)!="3fa25dbe97b0e2582033ed8fab43ee75c71e0e1694dc0598605f0e384de858a9":
        raise ValueError("Published workbench replay changed")
    events=sorted(json.loads(seed.read_bytes())["events"],key=lambda r:(r["timestamp"],int(r["id"])))
    if any((r["origin"],r["time_kind"])!=("LANL replay","elapsed") for r in events):
        raise ValueError("Mixed source or clock")
    return [r["id"] for r in events], pl.DataFrame([{"timestamp":r["timestamp"],"source_host":r["source"],
        "destination_host":r["destination"],"authentication_type":r["protocol"],"logon_type":"?",
        "success":{"success":True,"failure":False}[r["outcome"]]} for r in events])


def replay(path=None,event_id=None):
    if sha(model.OUT/"freeze.json")!=RELEASE:
        raise ValueError("Frozen release mismatch")
    frozen=json.loads((model.OUT/"freeze.json").read_bytes())
    if sha(model.OUT/"multi_source/receipt.json")!=frozen["receipts"]["multi_source"]:
        raise ValueError("Model manifest mismatch")
    ids,frame=archived_case() if path is None else intake.read_stream(path)
    if path is None and not event_id: event_id="13438830"
    if event_id is not None and event_id not in ids: raise ValueError("Unknown event in this stream")
    torch.set_num_threads(2)
    mods,voc,receipt=model.restore(model.OUT/"multi_source")
    scores=model.scored(mods,voc,frame)
    flags={}
    for arm in SHOW:
        rule=receipt["rules"][arm]
        flags[arm]=(scores[arm]>=rule["threshold"]) if rule["threshold_semantics"]=="inclusive" else (scores[arm]>rule["threshold"])
    i=ids.index(event_id) if event_id is not None else int(scores["tgnn"].argmax())
    return {"mode":"offline shadow; no journal writes","events":len(ids),"selection":("historical workbench case, not selected by these models" if path is None
            else "operator-specified" if event_id else "highest temporal score (not necessarily an alert)"),
            "event":ids[i],"from":frame["source_host"][i],"to":frame["destination_host"][i],
            "decisions":{a:{"score":float(scores[a][i]),"flag":bool(flags[a][i]),"all_stream_flags":int(flags[a].sum())} for a in SHOW},
            "earlier_observed_hops":observed_predecessors(frame,ids,i),
            "interpretation":"Earlier linked hosts do not establish common user, session, compromise, or an attack chain."}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--input",type=Path);p.add_argument("--event")
    args=p.parse_args()
    print(json.dumps(replay(args.input,args.event),indent=2,allow_nan=False))
