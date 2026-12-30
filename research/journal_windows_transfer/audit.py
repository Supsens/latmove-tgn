"""Aggregate identifier coverage in two pinned, previously recorded Windows captures."""
import argparse
import csv
import hashlib
import io
import ipaddress
import json
import urllib.request
import uuid
import zipfile
from collections import defaultdict
from datetime import datetime
from pathlib import Path

REV = "d9d40ef123d2c87d5d3df28c96bcab4f0faccc87"
BASE = f"https://raw.githubusercontent.com/OTRF/Security-Datasets/{REV}/datasets/atomic/"
CAPTURES = (
    ("SDWIN-191027055035", "windows/credential_access/host/rdp_interactive_taskmanager_lsass_dump.zip",
     "a7761e64c891162e949afebf367084a6dddd2f3dac7b91bce870fcf9f6206fba"),
    ("SDWIN-200806130039", "windows/discovery/host/covenant_getdomaingroup_ldap_searchrequest_domain_admins.zip",
     "af11d4d2140d8f9099cdeeb1b469af4dcfb94119f2c1072fb4c5f9e70d354876"),
)


def guid(row, field):
    try:
        return uuid.UUID(row.get(field, "")).int
    except ValueError:
        return 0


def address(value):
    try:
        ip = ipaddress.ip_address(value)
    except ValueError:
        return None
    ip = getattr(ip, "ipv4_mapped", None) or ip
    return None if ip.is_loopback or ip.is_unspecified else str(ip)


def host(value):
    name = value.strip().casefold().rstrip(".")
    if name in {"", "-", "localhost"}:
        return None
    try:
        ipaddress.ip_address(name)
    except ValueError:
        return name
    return None


def summarize(capture, rows):
    base = {"capture": capture, "archive_records": len(rows)}
    security = {}
    aliases = defaultdict(set)
    for row in rows:
        event = row["EventID"]
        provider = row.get("SourceName")
        if event == 3 and provider == "Microsoft-Windows-Sysmon":
            for side in ["Source", "Destination"]:
                ip = address(row.get(side + "Ip", ""))
                name = host(row.get(side + "Hostname", ""))
                if ip and name:
                    aliases[ip].add(name)
            local_side = {"true": "Source", "false": "Destination"}.get(str(row.get("Initiated")).lower())
            if local_side:
                ip = address(row.get(local_side + "Ip", ""))
                name = host(row["Hostname"])
                if ip and name:
                    aliases[ip].add(name)
        if provider == "Microsoft-Windows-Security-Auditing" and event in (4624, 4648, 4769):
            identity = (row["Hostname"].casefold(), row["Channel"].casefold(), str(row["RecordNumber"]))
            if identity in security:
                raise ValueError("Repeated Security record identity in fixed capture")
            security[identity] = row
    by_event = {event: [r for r in security.values() if r["EventID"] == event] for event in (4624, 4648, 4769)}
    for event, records in by_event.items():
        base[f"event_{event}"] = len(records)
        base[f"nonzero_logon_guid_{event}"] = sum(bool(guid(r, "LogonGuid")) for r in records)
    base["nonzero_target_guid_4648"] = sum(bool(guid(r, "TargetLogonGuid")) for r in by_event[4648])
    matches = []
    matched_logons = set()
    for event, field in [(4648, "LogonGuid"), (4648, "TargetLogonGuid"), (4769, "LogonGuid")]:
        pairs = [(a, b) for a in by_event[4624] for b in by_event[event]
                 if guid(a, "LogonGuid") and guid(a, "LogonGuid") == guid(b, field)
                 and (event == 4769 or a["Hostname"].casefold() == b["Hostname"].casefold())]
        matched_logons.update(id(a) for a, _ in pairs)
        matches.append({"capture": capture, "right_event": event, "right_field": field,
                        "joined_record_pairs": len(pairs),
                        "distinct_guid": len({guid(a, "LogonGuid") for a, _ in pairs}),
                        "distinct_4624": len({id(a) for a, _ in pairs}),
                        "distinct_right": len({id(b) for _, b in pairs})})
    network = [r for r in by_event[4624] if str(r.get("LogonType")) == "3"]
    edges = []
    for row in network:
        destinations = host(row["Hostname"])
        sources = aliases.get(address(row.get("IpAddress", "")), set())
        if len(sources) == 1 and destinations and destinations not in sources:
            edges.append((next(iter(sources)), destinations, datetime.fromisoformat(row["EventTime"])))
    base.update(matched_4624_any_join=len(matched_logons), network_logons=len(network),
                nonlocal_ip_network_logons=sum(bool(address(r.get("IpAddress", ""))) for r in network),
                named_cross_host_network_logons=len(edges),
                two_hop_candidates=sum(
                    b == c and len({a, b, d}) == 3 and 0 < (end-start).total_seconds() <= 300
                    for a, b, start in edges for c, d, end in edges))
    return base, matches


def write_csv(path, records):
    with path.open("w", newline="", encoding="utf8") as stream:
        writer = csv.DictWriter(stream, fieldnames=records[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--cache", type=Path, help="Read existing archives named <capture ID>.zip here")
    args = parser.parse_args()
    summary, joins, sources = [], [], []
    for capture, location, digest in CAPTURES:
        url = BASE + location
        if args.cache:
            data = (args.cache / (capture + ".zip")).read_bytes()
        else:
            with urllib.request.urlopen(url, timeout=60) as stream:
                data = stream.read()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError("Archive digest mismatch for " + capture)
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            [member] = archive.namelist()
            with archive.open(member) as stream:
                rows = [json.loads(line) for line in stream if line.strip()]
        result, correlations = summarize(capture, rows)
        summary.append(result)
        joins.extend(correlations)
        sources.append(dict(capture=capture, url=url, sha256=digest, member=member,
                            metadata=BASE + "_metadata/" + capture + ".yaml"))
    args.out.mkdir(parents=True, exist_ok=True)
    write_csv(args.out / "captures.csv", summary)
    write_csv(args.out / "correlations.csv", joins)
    (args.out / "sources.json").write_text(json.dumps(sources, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
