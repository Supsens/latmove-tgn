"""Backlogged synthetic authentication drill through the actual private pilot.

Publishes 30 minutes of simulated event timestamps all at once. This is NOT
a 30-minute wall-clock SLO test and does not measure per-record browser latency.
Uses a fresh OS temp directory; never opens an operator workspace.
"""
import argparse
import hashlib
import json
import platform
import sqlite3
import sys
import time
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory


def synthetic_rows(n):
    for i in range(n):
        burst=i%1500<3
        a=(i//1500)%64 if burst else i%64
        b=(a+(1 if burst else 1+i//64%63))%64
        yield dict(event_id=f"d{i:05d}",timestamp=1700000000+i//10,source=f"H-{a:02d}",
                   destination=f"H-{b:02d}",account=f"U-{a:02d}",protocol="Kerberos",
                   outcome="failure" if burst else "success")


def run():
    from fastapi.testclient import TestClient
    from scripts.tracepoint import create_app
    from scripts import tracepoint_pilot as impl
    n=18000
    with TemporaryDirectory(prefix="TracepointSyntheticDrill-",ignore_cleanup_errors=True) as tmp:
        workspace=Path(tmp)/"pilot"
        def app():
            return TestClient(create_app(pilot_dir=workspace,pilot_consent=True),base_url="http://127.0.0.1",
                              client=("127.0.0.1",55015))
        with app() as svc:
            src=workspace/"spool"/"synthetic.jsonl"
            staged=src.with_suffix(".part")
            with staged.open("wb") as f:
                for r in synthetic_rows(n):
                    f.write((json.dumps(r,separators=(",",":"))+"\n").encode())
            start=time.monotonic()
            staged.rename(src)
            while time.monotonic()-start<250:
                data=svc.get("/api/ops/readiness").json()["source"]
                if data["rows_seen"]>=n: break
                time.sleep(.1)
            elapsed=time.monotonic()-start
            if data["rows_seen"]!=n or data["delivered"]!=n or any(data[k] for k in ("duplicates","rejects","conflicts")):
                raise ValueError(f"Unreconciled source dispositions: {data}")
        with app() as svc:
            time.sleep(impl.POLL_SECONDS+.2)
            after=svc.get("/api/ops/readiness").json()["source"]
            if after["rows_seen"]!=n or after["delivered"]!=n: raise ValueError("Cursor changed on recovery")
        with closing(sqlite3.connect(workspace/"operations.sqlite")) as db:
            stored=db.execute("SELECT COUNT(*) FROM pilot_events").fetchone()[0]
            alerts=db.execute("SELECT COUNT(*) FROM ops_alerts").fetchone()[0]
        if stored!=n: raise ValueError("Row count mismatch")
        return dict(source="generated fictional aliases",events=n,hosts=64,event_seconds=1800,
            wall_clock_seconds_to_observed_drain=round(elapsed,3),observed_events_per_second=round(n/elapsed,1),
            rows_seen=data["rows_seen"],delivered=data["delivered"],duplicates=data["duplicates"],
            rejects=data["rejects"],conflicts=data["conflicts"],unique_events_after_restart=stored,
            rule_leads_after_restart=alerts,rule_id="repeated-auth-failure-v1",python=sys.version.split()[0],
            os=platform.platform(),rows_per_poll=impl.ROWS_PER_POLL,min_poll_gap_seconds=impl.POLL_SECONDS,
            pilot_module_sha256=hashlib.sha256(Path(impl.__file__).read_bytes()).hexdigest(),
            limits="One local backlogged synthetic run and orderly restart using an in-process HTTP test client. Not a paced field deployment, browser-latency benchmark or attacker detection rate.")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    if a.out.exists(): raise SystemExit("Choose a new evidence filename; existing drill receipts are immutable.")
    result=run(); a.out.parent.mkdir(parents=True,exist_ok=True)
    content=json.dumps(result,indent=2,sort_keys=True)+"\n";a.out.write_text(content,encoding="utf-8");print(content)
