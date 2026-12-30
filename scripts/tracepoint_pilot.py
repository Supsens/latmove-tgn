"""Passive, local-only pilot intake. Reads only finalized, pseudonymized auth exports."""

from __future__ import annotations

import asyncio
import hashlib
import os
import re
import sqlite3
import stat
import time
from contextlib import asynccontextmanager, closing, contextmanager
from itertools import groupby
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi import APIRouter
from pydantic import ValidationError

from latmove_tgn.api.live_schemas import LiveEvent
from scripts.ops_ingest import AuthSubmission
from scripts.ops_store import _append, _schema, _transaction

ORIGIN = "Authorized auth spool"
RULE = "Rule · 3 failures / 5 min"
POLL_SECONDS = 0.5
STALE_SECONDS = 120
MAX_LINE = 16 * 1024
MAX_FILE = 128 * 1024 * 1024
ROWS_PER_POLL = 256
_ALIAS = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")
_FILE = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,79}\.jsonl\Z")
_COLUMNS = ("rows_seen", "delivered", "duplicates", "conflicts", "rejects", "out_of_order")
_MODEL = {"status": "unavailable", "id": None, "sha256": None, "warm_up": None}
_LEGACY_METADATA_SHA = "67edd85342860fd391f640f6ed47d730358ecc6e7066a86ca03363e4e3edcfa7"
_LEGACY_BUNDLE_SHA = "60fe71c2e3c3e1410f52fe4ebe9acdd396f17b707fc1752a43f42ff88a5f6a82"
_DDL = (
    """CREATE TABLE IF NOT EXISTS pilot_state (
        singleton INTEGER PRIMARY KEY CHECK(singleton=1), version INTEGER NOT NULL,
        watermark INTEGER, last_arrival INTEGER)""",
    """CREATE TABLE IF NOT EXISTS pilot_files (
        name TEXT PRIMARY KEY, stamp TEXT NOT NULL, digest TEXT NOT NULL,
        size INTEGER NOT NULL, offset INTEGER NOT NULL,
        rows_seen INTEGER NOT NULL DEFAULT 0, delivered INTEGER NOT NULL DEFAULT 0,
        duplicates INTEGER NOT NULL DEFAULT 0, conflicts INTEGER NOT NULL DEFAULT 0,
        rejects INTEGER NOT NULL DEFAULT 0, out_of_order INTEGER NOT NULL DEFAULT 0)""",
    """CREATE TABLE IF NOT EXISTS pilot_events (
        event_id TEXT PRIMARY KEY REFERENCES ops_events(id), digest TEXT NOT NULL)""",
    """CREATE INDEX IF NOT EXISTS pilot_failure_context
        ON ops_events(origin,outcome,source,destination,account,timestamp)""",
    """CREATE INDEX IF NOT EXISTS pilot_predecessor_context
        ON ops_events(origin,destination,timestamp)""",
)


def _plain(details: os.stat_result) -> bool:
    return (not stat.S_ISLNK(details.st_mode)
            and not getattr(details, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def pilot_directory(path: Path, checkout: Path) -> Path:
    if not path.is_absolute() or (os.name == "nt" and path.drive.startswith("\\\\")):
        raise ValueError("Use an absolute, private local path for the pilot directory")
    # Check the unresolved path first: do not let a junction bypass the location guard.
    for ancestor in (path, *path.parents):
        try:
            if not _plain(ancestor.lstat()):
                raise ValueError("Pilot path cannot cross symbolic links or junctions")
        except FileNotFoundError:
            pass
    path = path.resolve()
    if (path == checkout or path.is_relative_to(checkout)
            or any(re.match(r"(?i)^(onedrive|dropbox|google drive|icloud)(?:$|[ -])", part)
                   for part in path.parts)
            or any(path.is_relative_to(Path(value).resolve()) for key, value in os.environ.items()
                   if key.lower() in {"onedrive", "onedrivecommercial", "onedriveconsumer"} and value)):
        raise ValueError("Pilot storage must be outside the checkout and synced folders")
    if os.name == "nt":
        from ctypes import windll
        # Fixed endpoint-local disks only; excludes mapped shares and removable drives.
        if windll.kernel32.GetDriveTypeW(str(path.anchor)) != 3:
            raise ValueError("Pilot storage must be on a fixed local drive")
    return path


@contextmanager
def _private_lock(root: Path):
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    lock = root / ".analyst.lock"
    for path in (lock, root / "operations.sqlite", root / "spool"):
        try:
            if not _plain(path.lstat()):
                raise ValueError("Pilot files and spool must not use links or junctions")
        except FileNotFoundError:
            pass
    with lock.open("a+b") as handle:
        handle.seek(0)
        if os.name == "nt":
            import msvcrt

            acquire = lambda: msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            acquire = lambda: fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            acquire()
        except OSError as exc:
            raise ValueError("This pilot workspace is already open") from exc
        yield  # Closing the handle releases the OS lock even after a process interruption.


def _stamp(details: os.stat_result) -> str:
    return f"{details.st_dev}:{details.st_ino}:{details.st_size}:{details.st_mtime_ns}"


def _event(line: bytes, *, beginning: bool) -> AuthSubmission:
    if beginning:
        line = line.removeprefix(b"\xef\xbb\xbf")
    result = AuthSubmission.model_validate_json(line)
    if result.timestamp is None or not all(_ALIAS.fullmatch(value) for value in (
            result.source, result.destination, result.account)):
        raise ValueError("Pilot requires Unix seconds and short pseudonymized identities")
    return result


def legacy_shadow_replay(root: Path, filename: str, bundle: Path) -> dict:
    """Deliberate local cold replay of one immutable segment, with no case-store side effects."""
    if not _FILE.fullmatch(filename):
        raise ValueError("Replay requires one finalized .jsonl basename under the pilot spool")
    spool = root / "spool"
    path = spool / filename
    details = path.lstat()
    if (not _plain(spool.lstat()) or not _plain(details) or not stat.S_ISREG(details.st_mode)
            or details.st_nlink != 1 or not 0 < details.st_size <= 8 * 1024**2):
        raise ValueError("Replay requires one regular, finalized local segment of at most 8 MiB")
    drafts, seen = [], set()
    wall = int(time.time())
    with path.open("rb") as handle:
        if _stamp(os.fstat(handle.fileno())) != _stamp(details):
            raise ValueError("Replay source changed during reading")
        while line := handle.readline(MAX_LINE + 1):
            if len(line) > MAX_LINE or not line.endswith(b"\n") or len(drafts) >= 10_000:
                raise ValueError("Replay requires terminated records and at most 10,000 rows")
            try:
                draft = _event(line, beginning=not drafts)
                if draft.event_id in seen or draft.timestamp > wall:
                    raise ValueError
            except ValueError:
                raise ValueError("Replay source contains invalid, repeated or future observations") from None
            drafts.append(draft)
            seen.add(draft.event_id)
        if _stamp(os.fstat(handle.fileno())) != _stamp(details):
            raise ValueError("Replay source changed during reading")
    if hashlib.sha256((bundle / "bundle.json").read_bytes().replace(b"\r\n", b"\n")
                      ).hexdigest() != _LEGACY_METADATA_SHA:
        raise ValueError("Legacy auth bundle metadata is not the pinned release")
    import torch
    from latmove_tgn.streaming.bundle import InferenceBundle
    from latmove_tgn.streaming.engine import StreamEngine

    torch.set_num_threads(2)
    inference = InferenceBundle(bundle)
    if inference.bundle_hash != _LEGACY_BUNDLE_SHA:
        raise ValueError("Legacy auth bundle is not the pinned release")
    environment = "tracepoint-pilot-legacy-auth-shadow"
    with TemporaryDirectory(prefix=".shadow-scratch-", dir=root) as scratch:
        with closing(StreamEngine(Path(scratch) / "replay.sqlite3", inference, environment,
                                  mode="replay", lateness_seconds=0)) as engine:
            for timestamp, group in groupby(sorted(drafts, key=lambda e: e.timestamp),
                                            key=lambda e: e.timestamp):
                batch = [LiveEvent(
                    environment_id=environment, producer_id="authorized-normalized-spool",
                    external_event_id=e.event_id, event_time_us=timestamp * 1_000_000,
                    timestamp_resolution_us=1_000_000, clock_provenance="Unix seconds from export",
                    source_host=e.source, destination_host=e.destination, user=e.account,
                    authentication_type=e.protocol, logon_type=e.logon_type, outcome=e.outcome,
                    connector_version="pilot-auth-jsonl-v1", original_event_ref=e.event_id,
                ) for e in group]
                if len(batch) > 512:
                    raise ValueError("Replay supports at most 512 observations per original second")
                engine.ingest_batch(batch)
                engine.process_ready()
            result = engine.db.execute("""SELECT count(*) AS scored,
                sum(json_extract(payload,'$.warm_up')) AS warm,
                min(CASE WHEN NOT json_extract(payload,'$.warm_up')
                    THEN json_extract(payload,'$.anomaly_score') END) AS low,
                max(CASE WHEN NOT json_extract(payload,'$.warm_up')
                    THEN json_extract(payload,'$.anomaly_score') END) AS high,
                sum(CASE WHEN NOT json_extract(payload,'$.warm_up')
                    THEN json_extract(payload,'$.is_alert') ELSE 0 END) AS flags
                FROM outbox""").fetchone()
    manifest = inference.manifest
    return {"mode": "retrospective cold shadow replay, not live pilot scoring",
            "model_id": "legacy-auth-only-tgn-s42", "bundle_sha256": inference.bundle_hash,
            "weights_sha256": manifest.weights_sha256, "threshold": manifest.threshold,
            "threshold_semantics": manifest.threshold_semantics, "warm_up_target": manifest.warm_up_events,
            "input_rows": len(drafts), "scored": result["scored"], "warm_up_scored": result["warm"] or 0,
            "post_warm_up_scored": result["scored"] - (result["warm"] or 0),
            "post_warm_up_score_min": result["low"], "post_warm_up_score_max": result["high"],
            "post_warm_up_flags": result["flags"] or 0,
            "unknown_outcomes": sum(e.outcome == "unknown" for e in drafts), "case_writes": 0}


def _deliver(conn: sqlite3.Connection, event: AuthSubmission, available: int,
             source_ref: str, watermark: int | None) -> tuple[str, bool]:
    assert event.timestamp is not None
    event_id = f"pilot:{event.event_id}"
    digest = hashlib.sha256(event.model_dump_json().encode("utf-8")).hexdigest()
    previous = conn.execute("SELECT digest FROM pilot_events WHERE event_id=?", (event_id,)).fetchone()
    if previous:
        return ("duplicates" if previous["digest"] == digest else "conflicts"), False
    context = {"timestamp": event.timestamp, "source": event.source,
               "destination": event.destination, "origin": ORIGIN, "time_kind": "unix_seconds"}
    record = dict(context, id=event_id, account=event.account, protocol=event.protocol,
                  outcome=event.outcome, available_at=available, source_ref=source_ref)
    alerts = []
    if event.outcome == "failure":
        failures = conn.execute("""SELECT id FROM ops_events WHERE origin=? AND outcome='failure'
            AND source=? AND destination=? AND account=? AND timestamp BETWEEN ? AND ?
            ORDER BY timestamp DESC, id LIMIT 3""",
            (ORIGIN, event.source, event.destination, event.account,
             event.timestamp - 300, event.timestamp)).fetchall()
        if len(failures) == 2:
            predecessors = conn.execute("""SELECT id FROM ops_events WHERE origin=? AND outcome='success'
                AND destination=? AND timestamp>=? AND timestamp<? AND source NOT IN (?,?)
                ORDER BY timestamp DESC, id LIMIT 8""", (ORIGIN, event.source, event.timestamp - 3600,
                event.timestamp, event.source, event.destination))
            alerts.append(dict(context, id=f"{event_id}:failures", event_id=event_id,
                title="Repeated authentication failures", detector=RULE,
                reason="Three observed failures on one host pair and account within five minutes. "
                       "Rule lead, not model output or confirmed lateral movement. "
                       "Same-second observations do not establish order.",
                evidence_event_ids=[r["id"] for r in [*failures, *predecessors]]))
    _append(conn, [record], alerts)
    conn.execute("INSERT INTO pilot_events VALUES(?,?)", (event_id, digest))
    return "delivered", watermark is not None and event.timestamp < watermark


class PilotSpool:
    def __init__(self, root: Path):
        self.root = root
        self.db = root / "operations.sqlite"
        self.spool = root / "spool"
        self.storage = "ok"
        self.pending_files = 0
        self.blocked_files = 0

    def _initialize(self):
        with _transaction(self.db, write=True) as conn:
            tables = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master "
                                                      "WHERE type='table'")}
            if tables and "pilot_state" not in tables:
                raise ValueError("Existing database is not a pilot journal")
            _schema(conn)
            for stmt in _DDL:
                conn.execute(stmt)
            conn.execute("INSERT OR IGNORE INTO pilot_state VALUES(1,1,NULL,NULL)")
            if conn.execute("SELECT version FROM pilot_state WHERE singleton=1").fetchone()[0] != 1:
                raise ValueError("Unsupported pilot journal version")
        self.spool.mkdir(exist_ok=True, mode=0o700)

    def _read_file(self, conn, path, details, known, budget):
        stamp = _stamp(details)
        if (not _plain(details) or not stat.S_ISREG(details.st_mode) or details.st_nlink != 1
                or details.st_size > MAX_FILE or not _FILE.fullmatch(path.name)):
            return 0, False, True
        if known is not None and known["stamp"] == stamp and known["offset"] == known["size"]:
            return 0, False, False
        offset = known["offset"] if known is not None else 0
        if budget == 0:
            return 0, True, False
        with path.open("rb") as source:
            if _stamp(os.fstat(source.fileno())) != stamp:
                return 0, False, True
            if known is None or known["stamp"] != stamp:
                digest = hashlib.file_digest(source, "sha256").hexdigest()
                if _stamp(os.fstat(source.fileno())) != stamp:
                    return 0, False, True
                if known is not None:
                    if known["digest"] != digest:
                        return 0, False, True
                    # A cold backup can have identical data with a different file identity.
                    conn.execute("UPDATE pilot_files SET stamp=? WHERE name=?", (stamp, path.name))
                    if offset == known["size"]:
                        return 0, False, False
                else:
                    if details.st_size:
                        source.seek(-1, os.SEEK_END)
                        if source.read(1) != b"\n":
                            return 0, False, True
                    conn.execute("""INSERT INTO pilot_files(name,stamp,digest,size,offset)
                        VALUES(?,?,?,?,0)""", (path.name, stamp, digest, details.st_size))
            source.seek(offset)
            now = int(time.time())
            state = conn.execute("SELECT * FROM pilot_state WHERE singleton=1").fetchone()
            watermark, last = state["watermark"], state["last_arrival"]
            counts = dict.fromkeys(_COLUMNS, 0)
            token = hashlib.sha256(path.name.encode("utf-8")).hexdigest()[:16]
            while source.tell() < details.st_size and counts["rows_seen"] < budget:
                position = source.tell()
                line = source.readline(MAX_LINE + 1)
                if not line:
                    raise OSError("Spool file became incomplete")
                counts["rows_seen"] += 1
                if len(line) > MAX_LINE:
                    while line and not line.endswith(b"\n"):
                        line = source.readline(MAX_LINE + 1)
                    counts["rejects"] += 1
                    continue
                try:
                    event = _event(line, beginning=position == 0)
                    if event.timestamp > now + 300:
                        raise ValueError("Future observation")
                except (ValidationError, ValueError):
                    counts["rejects"] += 1
                    continue
                disposition, late = _deliver(conn, event, now, f"spool:{token}:{position}", watermark)
                counts[disposition] += 1
                counts["out_of_order"] += int(late)
                if disposition == "delivered":
                    last = now
                    watermark = max(watermark, event.timestamp) if watermark is not None else event.timestamp
            offset = source.tell()
            if _stamp(os.fstat(source.fileno())) != stamp:
                raise OSError("Publication changed during intake; batch rolled back")
        fields = ",".join(f"{key}={key}+?" for key in _COLUMNS)
        conn.execute(f"UPDATE pilot_files SET offset=?,{fields} WHERE name=?",
                     (offset, *counts.values(), path.name))
        conn.execute("UPDATE pilot_state SET watermark=?,last_arrival=? WHERE singleton=1",
                     (watermark, last))
        return counts["rows_seen"], offset < details.st_size, False

    def poll(self) -> None:
        budget = ROWS_PER_POLL
        pending = blocked = 0
        try:
            if not _plain(self.spool.lstat()):
                raise OSError("Spool directory is not local")
            files = {p.name: p for p in self.spool.iterdir() if p.suffix.lower() == ".jsonl"}
            # One transaction binds dispositions, source cursors, and projected evidence.
            with _transaction(self.db, write=bool(files)) as conn:
                for known in conn.execute("SELECT name FROM pilot_files WHERE offset<size"):
                    blocked += int(known["name"] not in files)
                for name, path in sorted(files.items()):
                    known = conn.execute("SELECT * FROM pilot_files WHERE name=?", (name,)).fetchone()
                    try:
                        details = path.lstat()
                    except FileNotFoundError:
                        # Operator concurrently removed or corrected the file; recheck next poll.
                        blocked += 1
                        continue
                    rows, waiting, bad = self._read_file(conn, path, details, known, budget)
                    budget -= rows
                    pending += int(waiting)
                    blocked += int(bad)
        except (OSError, sqlite3.Error):
            self.storage = "blocked"
        else:
            self.pending_files, self.blocked_files, self.storage = pending, blocked, "ok"

    def readiness(self) -> dict:
        storage = self.storage
        try:
            with _transaction(self.db) as conn:
                counts = dict(conn.execute("SELECT " + ",".join(
                    f"coalesce(sum({name}),0) AS {name}" for name in _COLUMNS) + " FROM pilot_files").fetchone())
                status = conn.execute("SELECT * FROM pilot_state WHERE singleton=1").fetchone()
                last, watermark = status["last_arrival"], status["watermark"]
        except sqlite3.Error:
            storage = "blocked"
            counts, last, watermark = dict.fromkeys(_COLUMNS, None), None, None
        age = max(0, int(time.time()) - last) if last is not None else None
        source_state = ("blocked" if self.blocked_files or storage == "blocked"
                        else "waiting" if age is None else "fresh" if age <= STALE_SECONDS else "stale")
        event_lag = max(0, int(time.time()) - watermark) if watermark is not None else None
        return {"mode": "pilot", "status": "degraded", "model": dict(_MODEL),
                "rule": {"id": "repeated-auth-failure-v1", "status": "active", "name": RULE},
                "storage": storage, "source": dict(counts, label=ORIGIN, state=source_state,
                    pending_files=self.pending_files, blocked_files=self.blocked_files,
                    last_arrival=last, age_seconds=age, watermark=watermark,
                    event_lag_seconds=event_lag, stale_after_seconds=STALE_SECONDS)}

    def router(self) -> APIRouter:
        @asynccontextmanager
        async def lifespan(_):
            with _private_lock(self.root):
                self._initialize()
                stop = asyncio.Event()

                async def run():
                    while not stop.is_set():
                        await asyncio.to_thread(self.poll)
                        try:
                            await asyncio.wait_for(stop.wait(), POLL_SECONDS)
                        except TimeoutError:
                            pass

                task = asyncio.create_task(run())
                try:
                    yield
                finally:
                    stop.set()
                    await task

        router = APIRouter(prefix="/api/ops", lifespan=lifespan)
        router.add_api_route("/readiness", self.readiness, methods=["GET"])
        return router
