"""Passive-only PicoDomain public site holdout. No model, label-dependent telemetry filter or emulation."""
import argparse
import hashlib
import ipaddress
import json
import math
import shutil
import subprocess
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/external/blind_pico"
REV = "4581111701c78bdad42275b1b37e4e0a45ef368f"
BASE = f"https://raw.githubusercontent.com/iHeartGraph/PicoDomain/{REV}/"
SOURCES = {
    "redlog.xlsx": ("Red%20Log.xlsx", "7d8e197b50cac14d6044da1710113a10762331f6ee87caf82591a551f33e2fd7"),
    "zeek.7z": ("Zeek_Logs.7z", "9bf14456ed264b237c111e529d6552980828e7964cc6439b2f6e33659f5aaab0"),
}
LAB = ipaddress.ip_network("10.99.99.0/24")
# Independently transcribed Red Activity task -> first callback, 20 July 2019 UTC.
# IPs: 'Normal User Workstations' sheet. Every emitted NTLM row also carries hostname evidence.
DAY2 = [
    ("10.99.99.152", "10.99.99.30", "15:07:24", "15:07:47", "19-20"),
    ("10.99.99.30", "10.99.99.29", "17:11:20", "17:11:42", "36-37"),
    ("10.99.99.29", "10.99.99.27", "17:18:29", "17:18:45", "39-40"),
]


def check_inputs():
    for name, (_, expected) in SOURCES.items():
        src = DATA / name
        if not src.is_file() or hashlib.sha256(src.read_bytes()).hexdigest() != expected:
            raise ValueError(f"Missing or mismatched pinned input {src}; run --download to fetch missing files")


def download():
    DATA.mkdir(parents=True, exist_ok=True)
    for name, (remote, expected) in SOURCES.items():
        path = DATA / name
        if path.exists():
            continue  # never overwrite an unexpected existing input
        with urllib.request.urlopen(BASE + remote, timeout=120) as response:
            body = response.read(20_000_001)
        if hashlib.sha256(body).hexdigest() != expected:
            raise ValueError(f"Unexpected content for {name}")
        with path.open("xb") as out:
            out.write(body)
    check_inputs()


def raw(kind):
    # Only selected passive JSON logs, streamed as stdout. Never extract the archive to disk.
    tar = shutil.which("bsdtar") or shutil.which("tar")
    if not tar:
        raise RuntimeError("Install libarchive bsdtar (Windows tar.exe supports .7z)")
    with subprocess.Popen([tar, "-xOf", str(DATA / "zeek.7z"), f"*/{kind}.*.log"],
                          stdout=subprocess.PIPE) as proc:
        for line in proc.stdout:
            if line.strip():
                yield json.loads(line)
        if proc.wait():
            raise RuntimeError(f"Could not read {kind} with libarchive bsdtar (not GNU tar)")


def inside(ip):
    try:
        addr = ipaddress.ip_address(ip)
        return addr in LAB and addr not in (LAB.network_address, LAB.broadcast_address)
    except ValueError:
        return False


def edges(r, protocol, logon, success, elapsed=None):
    src, dst = r.get("id.orig_h"), r.get("id.resp_h")
    if src == dst or not inside(src) or not inside(dst):
        return None
    when = datetime.fromisoformat(r["ts"].replace("Z", "+00:00"))
    if when.tzinfo is None:
        raise ValueError("Expected explicit timezone in source telemetry")
    timestamp = int(when.timestamp()) if elapsed is None else math.ceil(when.timestamp() + elapsed)
    return {"timestamp": timestamp, "source_host": src, "destination_host": dst,
            "authentication_type": protocol, "logon_type": logon, "success": success,
            "event_id": f"{protocol}:{r['uid']}:{r['ts']}"}


def as_auth(kind, r):
    if type(r.get("success")) is not bool:
        return None
    if kind == "ntlm":
        return edges(r, "NTLM", "Network", r["success"])
    if kind == "kerberos" and r.get("request_type") == "AP" and r.get("id.resp_p") != 88:
        return edges(r, "Kerberos", "Network", r["success"])
    return None


def as_transport(r):
    if r.get("proto") != "tcp" or r.get("conn_state") != "SF":
        return None
    # Out-of-modality proxy: SF is TCP completion, NOT authenticated access.
    # Admission depends on final state, so never score an SF flag at flow start.
    elapsed = r.get("duration")
    if type(elapsed) not in (int, float) or not math.isfinite(elapsed) or elapsed < 0:
        return None
    return edges(r, "TCP connection", "Unknown", True, elapsed)


def references():
    def sec(clock):
        return int(datetime.fromisoformat("2019-07-20T" + clock + "+00:00").timestamp())
    return [{"path_id": "PicoDomain-2019-07-20-pivots", "hops": [
        {"source_host": s, "destination_host": d, "start": sec(t0) - 60, "end": sec(t1) + 60,
         "action_utc": t0, "callback_utc": t1, "red_activity_rows": cells}
        for s, d, t0, t1, cells in DAY2
    ]}]


def telemetry(transport=False):
    check_inputs()
    rows = []
    for kind in (("conn",) if transport else ("ntlm", "kerberos")):
        for line_number, r in enumerate(raw(kind), 1):
            row = as_transport(r) if transport else as_auth(kind, r)
            if row is not None:
                # Same UID can cover multiple events; include source ordinal as deterministic identifier.
                row["event_id"] += ":" + str(line_number)
                rows.append(row)
    return sorted(rows, key=lambda r: (r["timestamp"], r["event_id"]))


def load():
    return telemetry(), references()


def load_transport():
    return telemetry(transport=True), references()


def coverage(rows):
    return {"row_count": len(rows), "host_count": len({r[k] for r in rows for k in
            ("source_host", "destination_host")}), "per_date": dict(Counter(
            datetime.fromtimestamp(r["timestamp"], timezone.utc).date().isoformat()
            for r in rows)), "directed_rows_within_operator_timing": [
                sum(r["source_host"] == h["source_host"] and r["destination_host"] == h["destination_host"]
                    and h["start"] <= r["timestamp"] <= h["end"] for r in rows)
                for h in references()[0]["hops"]]}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--download", action="store_true", help="fetch pinned public artifacts if absent")
    args = p.parse_args()
    if args.download:
        download()
    strict, truth = load()
    trans, _ = load_transport()
    receipt = {"source_repository": "https://github.com/iHeartGraph/PicoDomain", "commit": REV,
               "inputs": {n: {"url": BASE + url, "sha256": sha} for n, (url, sha) in SOURCES.items()},
               "capture": "All three published days; internal nonself unicast; held-out source",
               "reference": truth, "strict_auth": coverage(strict), "tcp_flow_secondary": coverage(trans),
               "timing": "Original manual action/callback interval plus 60s either side (publisher section VI.A).",
               "limitation": "Day-2 four-host path only. Not red-team event IDs or the entire intrusion. "
                             "A repeated pair of regular SMB NTLM successes overlaps hop 1; "
                             "time and endpoints alone do not prove malicious session attribution. "
                             "Auth unknown/AS/TGS excluded, no outcome imputation. "
                             "NTLM uses the published negotiation timestamp; the outcome becomes available later. "
                             "This is retrospective completed-record replay, not online alert latency. "
                             "Transport observation uses ceil(conn.ts + duration), not connection-start time or target login."}
    (DATA / "coverage.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf8")
    print(json.dumps({k: receipt[k] for k in ("strict_auth", "tcp_flow_secondary")}, indent=2))


if __name__ == "__main__":
    main()
