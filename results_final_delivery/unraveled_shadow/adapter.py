"""Normalize only canonical authentication events in publisher-processed log files."""
import csv
import hashlib
import io
import ipaddress
import json
import re
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import quote

import polars as pl
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from results_final_delivery.real_shadow_workload.workload import LOGONS, PACKAGES

ROOT=Path(__file__).resolve().parents[2]
PRIVATE=ROOT/".build"/"unraveled-shadow-data"/"verified-multiline"
REF="d2ea90055d82fa448ab20588a13e3ec8bfd74816"
API="https://gitlab.com/api/v4/projects/35594914/repository"
COLS=["timestamp","source_host","destination_host","authentication_type","logon_type","success"]
SSH=re.compile(r"^([A-Z][a-z]{2}\s+\d{1,2}\s+\d\d:\d\d:\d\d)\s+\S+\s+sshd\[\d+\]:\s+(Accepted|Failed)\s+\S+\s+for\s+.+?\s+from\s+(\S+)\s+port\s+\d+\b")
DISALLOWED={"","-","?","unknown","n/a","none","(null)","null","0.0.0.0","::"}
WINDOWS_AUTH=re.compile(r"\.csv$")
LIMIT=500<<20


def digest(b):
    return hashlib.sha256(b).hexdigest()


def endpoint(raw, cap, allow_name):
    s=raw.strip().casefold().rstrip(".")
    if s in DISALLOWED:
        return None
    if s=="localhost":
        s=cap
    try:
        ip=ipaddress.ip_address(s)
        ip=getattr(ip,"ipv4_mapped",None) or ip
        if ip.is_unspecified:
            return None
        s=cap if ip.is_loopback else str(ip)
    except ValueError:
        if not allow_name or not re.fullmatch(r"[a-z0-9][a-z0-9_.-]{0,252}",s):
            return None
        s="name:"+s
    return "h"+digest(("unraveled-host:"+s).encode())[:24]


def record(t, cap, source, auth, logon, success, stage, identity):
    if not source or stage.casefold().strip() in DISALLOWED:
        return None
    return dict(timestamp=int(t.replace(tzinfo=UTC).timestamp()),
        source_host=source,destination_host=endpoint(cap,cap,False),
        authentication_type=auth,logon_type=logon,success=bool(success),
        label=int(stage.casefold().strip()=="lateral movement"),
        fingerprint=digest(identity.encode()))


def ssh(row,cap):
    if len(row)<5:
        return None
    msg=",".join(row[:-4]).strip()
    m=SSH.match(msg)
    if not m:
        return None
    data=record(datetime.strptime("2021 "+m[1],"%Y %b %d %H:%M:%S"),cap,
        endpoint(m[3],cap,False),"SSH","RemoteInteractive",m[2]=="Accepted",row[-3],msg)
    if data is not None:
        data["source_evidence"]="explicit_address"
    return data


def field(text,name):
    m=re.search(r"(?im)^\s*"+re.escape(name)+r":[ \t]*([^\r\n,]*)",text)
    return m[1].strip() if m else ""


def windows(row,cap):
    if (len(row) not in (6,10) or row[2].strip().casefold()!="microsoft-windows-security-auditing"
            or row[3].strip() not in {"4624","4625"}):
        return None
    msg=row[5]
    pre=msg.splitlines()[0].rsplit(",",4) if msg else []
    embedded=pre[1:] if (len(pre)==5 and pre[-2].strip().casefold() in
        {"benign","detected","mitigated"} and pre[-1].strip().casefold() in {"none","ah","sh","apt"}) else None
    external=row[-4:] if len(row)==10 else None
    if not (external or embedded) or (external and embedded and external[1].strip()!=embedded[1].strip()):
        return None
    annotation=external or embedded
    tags=","+",".join(annotation)
    # The publisher injected the trailing four CSV labels onto some lines inside quoted messages.
    msg="\n".join(line.rstrip().removesuffix(tags).rstrip() for line in msg.splitlines())
    src=endpoint(field(msg,"Source Network Address"),cap,False)
    evidence="explicit_address"
    if src is None:
        src=endpoint(field(msg,"Workstation Name"),cap,True)
        evidence="workstation_name_unresolved_alias"
    t=datetime.strptime(row[1].strip(),"%m/%d/%Y %I:%M:%S %p")
    data=record(t,cap,src,PACKAGES.get(field(msg,"Authentication Package").casefold(),"Unknown"),
        LOGONS.get(field(msg,"Logon Type"),"Unknown"),row[3].strip()=="4624",annotation[1],
        row[1].strip()+"|"+row[3].strip()+"|"+msg)
    if data is not None:
        data["source_evidence"]=evidence
    return data


def merge_exports(exports):
    merged={}
    conflicts=set()
    dups=0
    for batch in exports:
        seen=Counter()
        for e in batch:
            fp=e["fingerprint"]
            key=(fp,seen[fp])
            seen[fp]+=1
            if key not in merged:
                merged[key]=e
            elif merged[key]["label"]!=e["label"]:
                conflicts.add(key)
            else:
                dups+=1
    rows=[e for k,e in merged.items() if k not in conflicts]
    return sorted(rows,key=lambda e:(e["timestamp"],e["fingerprint"])),dups,len(conflicts)


def session():
    s=requests.Session()
    s.mount("https://",HTTPAdapter(max_retries=Retry(total=6,backoff_factor=0.35,
        status_forcelist=[429,502,503,504],allowed_methods=["GET","HEAD"])))
    return s


def source_entries():
    entries=[]
    with session() as s:
        for kind in ["auth","windows"]:
            path="data/host-logs/"+kind
            r=s.get(API+"/tree",params=dict(ref=REF,path=path,per_page=100),timeout=30)
            r.raise_for_status()
            for e in r.json():
                if re.fullmatch(r"[0-9_]+-auth_labeled|[0-9_]+-windows-securityevents(?:-ansible|-user)?_labeled\.csv",e["name"]):
                    entries.append(e)
    if len(entries)!=14:
        raise ValueError("fixed repository inventory differs from 14 canonical sources")
    return sorted(entries,key=lambda e:e["path"])


def cache_write(path,obj):
    body=json.dumps(obj,sort_keys=True,separators=(",",":")).encode()
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_bytes(digest(body).encode()+b"\n"+body)


def cache_read(path,git):
    signature,body=path.read_bytes().split(b"\n",1)
    if signature.decode()!=digest(body):
        raise ValueError("private cache digest mismatch")
    obj=json.loads(body)
    if obj["metadata"]["git_blob"]!=git:
        raise ValueError("private cache source mismatch")
    return obj


def ingest(e):
    p=e["path"]
    kind=p.split("/")[2]
    cap=e["name"].split("-")[0].replace("_",".")
    cache=PRIVATE/"normalized-parts"/(e["id"]+"-"+digest(Path(__file__).read_bytes())[:12]+".json")
    if cache.is_file():
        obj=cache_read(cache,e["id"])
        return kind,cap,obj["rows"],obj["metadata"]
    with session() as s, s.get(API+"/files/"+quote(p,safe="")+"/raw",params=dict(ref=REF),
                               stream=True,timeout=(20,90)) as r:
        r.raise_for_status()
        r.raw.decode_content=True
        data=r.raw.read(LIMIT+1)
        if len(data)>LIMIT:
            raise ValueError("file exceeds fixed input cap")
    git=hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()
    if git!=e["id"]:
        raise ValueError("unverified publisher blob "+p)
    csv.field_size_limit(12<<20)
    if data.startswith((b"\xff\xfe",b"\xfe\xff")):
        encoding="utf-16"
    else:
        try:
            data.decode("utf-8-sig")
            encoding="utf-8-sig"
        except UnicodeDecodeError:
            encoding="latin1"
    reader=csv.reader(io.TextIOWrapper(io.BytesIO(data),encoding=encoding,newline=""))
    header=next(reader)
    expected=["Activity","Stage","DefenderResponse","Signature"]
    if header[-4:]!=expected:
        raise ValueError(f"unexpected {kind} label fields")
    n=0
    counter=Counter()
    out=[]
    for row in reader:
        n+=1
        if kind=="windows" and len(row)>3 and row[3] in ("4624","4625"):
            counter[row[3]]+=1
        item=ssh(row,cap) if kind=="auth" else windows(row,cap)
        if item is not None:
            out.append(item)
    meta=dict(path=p,git_blob=git,sha256=digest(data),byte_count=len(data),csv_records=n,
              eligible_pre_dedup=len(out),eligible_positives_pre_dedup=sum(x["label"] for x in out),
              windows_login_id_counts=dict(counter))
    print(f"{kind} source: {n} records, {len(out)} eligible, {meta['eligible_positives_pre_dedup']} positives",flush=True)
    cache_write(cache,dict(rows=out, metadata=meta))
    return kind,cap,out,meta


def prepare():
    entries=source_entries()
    buckets=defaultdict(list)
    with ThreadPoolExecutor(max_workers=2) as pool:
        for kind,cap,rows,meta in pool.map(ingest,entries):
            buckets[kind,cap].append((rows,meta))
    allrows=[]
    cohorts=[]
    for i,((kind,_),group) in enumerate(sorted(buckets.items()),start=1):
        cohort=("SSH" if kind=="auth" else "Windows")+f"-{i:02}"
        rows,dups,conflicts=merge_exports(x[0] for x in group)
        for r in rows:
            allrows.append({**{k:r[k] for k in COLS+["label","source_evidence"]},"cohort":cohort})
        cohorts.append(dict(cohort=cohort,os=kind,events=len(rows),positives=sum(r["label"] for r in rows),
            nonloop_positives=sum(r["label"] for r in rows if r["source_host"]!=r["destination_host"]
                                  and r["source_evidence"]=="explicit_address"),
            overlapping_duplicates_removed=dups,conflicting_physical_keys_removed=conflicts,
            files=[x[1] for x in group]))
    PRIVATE.mkdir(parents=True,exist_ok=True)
    dest=PRIVATE/"events.parquet"
    if dest.exists():
        raise FileExistsError("Refusing to overwrite frozen normalized events")
    pl.DataFrame(allrows).write_parquet(dest)
    summary=dict(commit=REF,source="https://gitlab.com/asu22/unraveled",cohorts=cohorts,
        normalized_parquet_sha256=digest(dest.read_bytes()),total_events=len(allrows),
        positives=sum(r["label"] for r in allrows))
    (PRIVATE/"intake.json").write_text(json.dumps(summary,indent=2)+"\n",encoding="utf8")
    print(f"Captured {len(allrows)} eligible records, {summary['positives']} positives across {len(cohorts)} hosts")


if __name__=="__main__":
    prepare()
