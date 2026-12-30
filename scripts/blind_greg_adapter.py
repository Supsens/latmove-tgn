"""SIM-001 whole-release eligibility audit, not a path label generator.

Download the publisher's static ZIP as data/external/blind_greg/sim001.zip:
https://huggingface.co/datasets/gregalr/cyber_simulation_json_format
Run: python -m scripts.blind_greg_adapter
No publisher code is imported; raw commands or account strings are not exported.
"""
from __future__ import annotations

import hashlib
import ipaddress
import json
import zipfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "data/external/blind_greg"
ZIP_SHA = "b02f80fa9a2fb1c141a831cdbec2d92f301909b9292713190f2a1537f172e187"
CAMPAIGN = "ATK_70246"  # publisher's sole SIM-001 campaign


def auth_candidate(row: dict) -> bool:
    """Permissive screen (necessary evidence, not proof of lateral access)."""
    if row.get("log_type") != "windows_security_event" or str(row.get("success")).lower() != "true":
        return False
    typ = str(row.get("event_type", "")).lower()
    return str(row.get("event_id")) == "4624" or any(w in typ for w in ("login", "logon", "auth", "token"))


def ip_pair(row: dict) -> tuple[str, str] | None:
    try:
        src, dst = (ipaddress.ip_address(row[k]) for k in ("source_ip", "destination_ip"))
    except (ValueError, KeyError):
        return None
    return (str(src), str(dst)) if src != dst else None


def link_count(rows: list[dict]) -> int:
    """Count even temporally distant, direction-compatible pairs (upper bound, not truth)."""
    clean = [(r["timestamp"], pair) for r in rows if (pair := ip_pair(r)) is not None]
    return sum(a < b and first[1] == second[0] for a, first in clean for b, second in clean)


def audit() -> dict:
    src = ROOT / "sim001.zip"
    with src.open("rb") as file:
        if hashlib.file_digest(file, "sha256").hexdigest() != ZIP_SHA:
            raise ValueError("Wrong/truncated SIM-001 download")
    totals: Counter = Counter()
    windows_types: Counter = Counter()
    remote_types: Counter = Counter()
    candidate_rows = []
    with zipfile.ZipFile(src) as archive:
        members = sorted(n for n in archive.namelist() if n.endswith(".json"))
        for name in members:
            with archive.open(name) as rows:
                for line in rows:
                    totals["source_rows"] += 1
                    if b"ATK_70246" not in line:
                        continue
                    row = json.loads(line)
                    if row.get("attack_id") != CAMPAIGN:
                        continue
                    totals["tagged_rows"] += 1
                    if row.get("log_type") != "windows_security_event":
                        continue
                    totals["tagged_windows_rows"] += 1
                    windows_types[str(row.get("event_type"))] += 1
                    if str(row.get("stage_number")) in {"7", "8", "9", "10"}:
                        totals["remote_stage_tagged_windows"] += 1
                        remote_types[str(row.get("event_type"))] += 1
                    if auth_candidate(row):
                        totals["permissive_auth_candidates"] += 1
                        pair = ip_pair(row)
                        if pair:
                            totals["candidates_with_distinct_source_destination_ip"] += 1
                        candidate_rows.append({k:row.get(k) for k in ("timestamp","event_id","event_type","hostname",
                                                                    "source_ip","destination_ip","stage_number")})
    totals["strictly_later_direction_compatible_pairs"] = link_count(candidate_rows)
    totals["successful_4624_rows"] = sum(str(r["event_id"]) == "4624" for r in candidate_rows)
    return dict(zip_sha256=ZIP_SHA, campaign_id=CAMPAIGN, daily_members=len(members), totals=dict(totals),
                source_tagged_windows_types=dict(windows_types), remote_stage_types=dict(remote_types),
                permissive_auth_rows=candidate_rows,
                warning="Remote-service protocols, permitted connections, and stage/identity changes alone do not prove successful host logons or an ordered pivot path.")


if __name__ == "__main__":
    out = audit()
    (ROOT / "eligibility.json").write_text(json.dumps(out, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"daily_members":out["daily_members"],"totals":out["totals"]},sort_keys=True))
