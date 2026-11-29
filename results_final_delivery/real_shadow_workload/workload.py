"""Fixed COMISET REAL prefix, admitted directed authentication events only."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import struct
import zlib
from collections import Counter
from datetime import datetime
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
BUILD = ROOT / ".build" / "real-shadow-data"
MEMBER = "Comiset23_Real_Environment_Dataset.json"
URL = "https://zenodo.org/records/15375146/files/Comiset23_Real_Environment_Dataset.zip?download=1"
ZIP_LEN = 31_701_737_521
COMP_CAP, RAW_CAP, ROW_CAP = 32 << 20, 150 << 20, 1_000_000
ZIP_MD5_FROM_PUBLISHER = "1718e161dc50b8c49e00020b596974d3"
LOGONS = {"2":"Interactive","3":"Network","4":"Batch","5":"Service","7":"Unlock",
          "8":"NetworkCleartext","9":"NewCredentials","10":"RemoteInteractive",
          "11":"CachedInteractive","12":"CachedRemoteInteractive","13":"CachedUnlock"}
PACKAGES = {i.casefold():i for i in ["Kerberos","NTLM","Negotiate","MICROSOFT_AUTHENTICATION_PACKAGE_V1_0"]}
MISSING = {"", "-", ".", "?", "unknown", "n/a", "null", "none", "localhost",
           "(null)", "127.0.0.1", "::1", "0.0.0.0", "::", "anonymous"}


def check_sha(blob, expected=None):
    computed = hashlib.sha256(blob).hexdigest()
    if expected is not None and computed != expected:
        raise ValueError("input hash mismatch")
    return computed


def fetch():
    hdr = {"Range":f"bytes=0-{COMP_CAP-1}", "Accept-Encoding":"identity",
           "User-Agent":"Tracepoint-Research-Workload/1.0"}
    with urlopen(Request(URL, headers=hdr), timeout=90) as r:
        if r.status != 206 or r.headers.get("Content-Range") != f"bytes 0-{COMP_CAP-1}/{ZIP_LEN}":
            raise ValueError("server did not return the exact bounded range")
        if r.headers.get("Content-Encoding", "identity") != "identity":
            raise ValueError("transfer encoded")
        data = r.read(COMP_CAP + 1)
    if len(data) != COMP_CAP:
        raise ValueError("short or overlong range")
    return data


def inflate_member(prefix, limit):
    o = 4 if prefix[:4] == b"PK\x07\x08" else 0
    if prefix[o:o+4] != b"PK\x03\x04":
        raise ValueError("invalid local ZIP member header")
    flags, method = struct.unpack_from("<HH", prefix, o+6)
    n, x = struct.unpack_from("<HH", prefix, o+26)
    if flags & 1 or method != 8 or prefix[o+30:o+30+n] != MEMBER.encode():
        raise ValueError("unexpected archive member or compression")
    if not 0 < limit <= RAW_CAP:
        raise ValueError("invalid inflate cap")
    return zlib.decompressobj(-15).decompress(prefix[o+30+n+x:], limit)


def event_second(value):
    try:
        stamp = datetime.fromisoformat(value)
        return int(stamp.timestamp()) if stamp.utcoffset() is not None else None
    except (OverflowError, TypeError, ValueError):
        return None


def host_token(value, ids):
    if not isinstance(value, str):
        return None
    key = value.strip().casefold().rstrip(".")
    if key in MISSING or not re.fullmatch(r"[a-z0-9][a-z0-9_.-]{0,252}", key):
        return None
    # Ordinal pseudonyms retain equality; no raw identifier, digest dictionary, or account is written.
    if key not in ids:
        ids[key] = f"h{len(ids)+1}"
    return ids[key]


def map_prefix(raw):
    excluded, candidates, event_ids = Counter(), [], Counter()
    ids = {}
    first = last = None
    complete = backwards = tail = 0
    buf = io.BytesIO(raw)
    while complete < ROW_CAP:
        line = buf.readline()
        if not line:
            break
        if not line.endswith(b"\n"):
            tail = len(line)
            break
        complete += 1
        obj = json.loads(line)["_source"]
        code = str(obj.get("event_id", ""))
        second = event_second(obj.get("event_original_time"))
        if second is not None:
            if first is None:
                first = second
            if last is not None and second < last:
                backwards += 1
            last = second
        if code not in ("4624", "4625"):
            excluded["other_event_id"] += 1
            continue
        event_ids[code] += 1
        if obj.get("source_name", "").casefold() != "microsoft-windows-security-auditing":
            excluded["other_provider"] += 1
            continue
        if second is None:
            excluded["missing_or_invalid_time"] += 1
            continue
        source = host_token(obj.get("WorkstationName"), ids)
        dest = host_token(obj.get("host_name"), ids)
        if not source:
            excluded["missing_workstation_name"] += 1
        elif not dest:
            excluded["missing_destination_host"] += 1
        elif source == dest:
            excluded["self_logon"] += 1
        else:
            candidates.append(dict(timestamp=second, source_host=source, destination_host=dest,
                authentication_type=PACKAGES.get(str(obj.get("AuthenticationPackageName")).casefold(), "Unknown"),
                logon_type=LOGONS.get(str(obj.get("LogonType")), "Unknown"), success=code=="4624"))
    events = sorted((e for e in candidates if e["timestamp"] not in {first,last}),
                    key=lambda e:e["timestamp"])
    excluded["boundary_second"] += len(candidates)-len(events)
    assert complete == len(events) + sum(excluded.values())
    return events, dict(complete_records=complete, incomplete_tail_bytes=tail,
        boundary_first_observed_second=first, boundary_last_observed_second=last,
        out_of_order_second_transitions=backwards, selected_id_counts=dict(event_ids),
        exclusions=dict(excluded), admitted_records=len(events),
        admitted_hosts=len({e[k] for e in events for k in ("source_host","destination_host")}))


def acquire(expected=None):
    compressed = fetch()
    digest = check_sha(compressed, expected)
    raw = inflate_member(compressed, RAW_CAP)
    events, audit = map_prefix(raw)
    norm = b"".join((json.dumps(i,sort_keys=True,separators=(",",":"))+"\n").encode() for i in events)
    audit.update(archive_url=URL, archive_member=MEMBER, archive_size_bytes=ZIP_LEN,
        publisher_full_archive_md5_not_verified=ZIP_MD5_FROM_PUBLISHER,
        compressed_prefix_bytes=len(compressed), compressed_prefix_sha256=digest,
        inflated_prefix_bytes=len(raw), inflated_prefix_sha256=check_sha(raw),
        normalized_sha256=check_sha(norm), notes="Fixed export prefix; not full time coverage or labeled ground truth.")
    BUILD.mkdir(parents=True, exist_ok=True)
    for path, data in [(BUILD/"normalized.jsonl",norm),
                       (BUILD/"selection.json",(json.dumps(audit,indent=2,sort_keys=True)+"\n").encode())]:
        if path.exists() and path.read_bytes() != data:
            raise FileExistsError(f"Refusing to replace different frozen output: {path.name}")
        if not path.exists():
            path.write_bytes(data)
    print(json.dumps(audit, indent=2, sort_keys=True))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--expect-sha256", help="required prefix fingerprint for reproducing the audit")
    acquire(p.parse_args().expect_sha256)
