"""Normalize an explicitly selected, local Windows Security XML export. No event-log access."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import sqlite3
from collections import Counter
from contextlib import closing
from datetime import UTC, datetime
from ipaddress import IPv6Address, ip_address
from xml.etree import ElementTree as ET
from xml.parsers import expat

from fastapi import APIRouter, HTTPException, Request
from starlette.concurrency import run_in_threadpool

from scripts.ops_store import require_local_origin

LIMIT = 1024 * 1024
NS = "{http://schemas.microsoft.com/win/2004/08/events/event}"
LOGON = {
    "2": "Interactive",
    "3": "Network",
    "4": "Batch",
    "5": "Service",
    "7": "Unlock",
    "8": "NetworkCleartext",
    "9": "NewCredentials",
    "10": "RemoteInteractive",
    "11": "CachedInteractive",
    "12": "CachedRemoteInteractive",
    "13": "CachedUnlock",
}
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
INSTANT = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.(\d{1,7}))?(?:Z|[+-]\d\d:\d\d)")


def alias_key(db):
    with closing(sqlite3.connect(db, timeout=10)) as conn, conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS ops_windows_key "
            "(id INTEGER PRIMARY KEY CHECK(id=1), k BLOB NOT NULL)"
        )
        conn.execute("INSERT OR IGNORE INTO ops_windows_key VALUES (1,?)", (os.urandom(32),))
        key = conn.execute("SELECT k FROM ops_windows_key WHERE id=1").fetchone()[0]
        if len(key) != 32:
            raise ValueError("Workspace pseudonym key is invalid.")
        return key


def token(key, kind, *parts):
    body = json.dumps([kind, *parts], ensure_ascii=True, separators=(",", ":")).encode()
    return kind + "-" + hmac.new(key, body, hashlib.sha256).hexdigest()[:24]


def normalize(raw: bytes, key: bytes):
    if not 0 < len(raw) <= LIMIT:
        raise ValueError("Choose an XML export of 1 MiB or less.")

    def forbid(*_):
        raise ValueError("Document type declarations are not supported.")

    # Refuse DTDs before expansion, including UTF-16 input. Do not resolve entities or URLs.
    guard = expat.ParserCreate()
    guard.StartDoctypeDeclHandler = forbid
    try:
        guard.Parse(raw, True)
        root = ET.fromstring(raw)
    except (ET.ParseError, expat.ExpatError, LookupError, UnicodeError):
        raise ValueError(
            "Invalid Windows Event Viewer XML export; EVTX binary is not supported."
        ) from None
    if root.tag == NS + "Event":
        events = [root]
    elif root.tag in {"Events", NS + "Events"}:
        events = root.findall(NS + "Event")
    else:
        raise ValueError("Choose an Event Viewer XML document with Event or Events as its root.")
    if len(events) > 2000:
        raise ValueError("Choose an export with no more than 2,000 events.")
    rows, skipped = [], {"unsupported": 0, "incomplete": 0}
    for event in events:
        system = event.find(NS + "System")

        def sys(name, system=system):
            return (system.findtext(NS + name) or "").strip() if system is not None else ""

        provider = system.find(NS + "Provider") if system is not None else None
        kind = sys("EventID")
        if (
            provider is None
            or provider.get("Name") != "Microsoft-Windows-Security-Auditing"
            or sys("Channel") != "Security"
            or kind not in {"4624", "4625"}
        ):
            skipped["unsupported"] += 1
            continue
        fields = {
            el.get("Name"): (el.text or "").strip()
            for el in event.findall(NS + "EventData/" + NS + "Data")
        }

        def present(value):
            return bool(value) and value.casefold() not in {"-", "?", "(null)"}

        host, record = sys("Computer"), sys("EventRecordID")
        account = fields.get("TargetUserName", "")
        workstation, addr = fields.get("WorkstationName", ""), fields.get("IpAddress", "")
        source = workstation
        if not present(source):
            try:
                ip = ip_address(addr)
                if isinstance(ip, IPv6Address) and ip.ipv4_mapped:
                    ip = ip.ipv4_mapped
                source = "" if ip.is_unspecified else host if ip.is_loopback else str(ip)
            except ValueError:
                source = ""
        stamp = system.find(NS + "TimeCreated")
        instant = stamp.get("SystemTime", "") if stamp is not None else ""
        try:
            match = INSTANT.fullmatch(instant)
            if not match:
                raise ValueError
            dt = datetime.fromisoformat(instant.replace("Z", "+00:00"))
            delta = dt.astimezone(UTC) - EPOCH
            timestamp = delta.days * 86400 + delta.seconds
            canonical_tick = timestamp * 10_000_000 + int((match[1] or "").ljust(7, "0"))
            if timestamp < 0:
                raise ValueError
        except (ValueError, OverflowError):
            timestamp = None
        if (
            not all(map(present, (source, host, account)))
            or not re.fullmatch(r"[0-9]{1,20}", record)
            or timestamp is None
        ):
            skipped["incomplete"] += 1
            continue
        proto = {"kerberos": "Kerberos", "ntlm": "NTLM", "negotiate": "Negotiate"}.get(
            fields.get("AuthenticationPackageName", "").casefold(), "Unknown"
        )
        rows.append(
            {
                "event_id": token(key, "win", host.casefold(), int(record), canonical_tick),
                "timestamp": timestamp,
                "source": token(key, "host", source.casefold()),
                "destination": token(key, "host", host.casefold()),
                "protocol": proto,
                "account": token(
                    key, "acct", fields.get("TargetDomainName", "").casefold(), account.casefold()
                ),
                "outcome": "success" if kind == "4624" else "failure",
                "logon_type": LOGON.get(fields.get("LogonType"), "Unknown"),
            }
        )
    if not rows:
        raise ValueError(
            f"No usable 4624/4625 logons. Unsupported: {skipped['unsupported']}; "
            f"incomplete: {skipped['incomplete']}."
        )
    if len({r["event_id"] for r in rows}) != len(rows):
        raise ValueError(
            "Duplicate source record IDs in this export; select a nonoverlapping export."
        )
    if max(Counter(r["timestamp"] for r in rows).values()) > 512:
        raise ValueError(
            "More than 512 logons share a second; this application cannot split that group safely."
        )
    return {"events": sorted(rows, key=lambda r: r["timestamp"]), "skipped": skipped}


def windows_router(db):
    router = APIRouter()

    @router.post("/api/ops/windows-preview")
    async def preview(request: Request):
        require_local_origin(request)
        if request.headers.get("content-type", "").split(";")[0] not in {
            "application/xml",
            "text/xml",
        }:
            raise HTTPException(415, "Choose a Windows Event Viewer XML export.")
        buf = bytearray()
        async for chunk in request.stream():
            if len(buf) + len(chunk) > LIMIT:
                raise HTTPException(413, "Choose an XML export of 1 MiB or less.")
            buf.extend(chunk)

        def convert():
            return normalize(bytes(buf), alias_key(db))

        try:
            return await run_in_threadpool(convert)
        except ValueError as e:
            raise HTTPException(422, str(e)) from None

    return router
