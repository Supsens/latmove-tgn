"""Tracepoint's offline operational store. No model, network, or research-file dependency."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import asynccontextmanager, closing, contextmanager
from datetime import UTC, datetime
from ipaddress import ip_address
from pathlib import Path
from typing import Annotated, Any, Literal
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Status = Literal["open", "in_review", "escalated", "closed"]
Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=256)]
Identifier = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9_.:-]{1,160}$")]
Note = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
Assignee = Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)]
TimeKind = Literal["lanl_elapsed_seconds", "elapsed", "unix_seconds"]
Row = dict[str, Any]
_LEGACY_RUN = "tgn-s42-b1000-64ec36fb7d"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class _Review(_Strict):
    status: Status
    note: Note
    assignee: Assignee
    expected_revision: int = Field(ge=0, le=2**31 - 1)


class _Event(_Strict):
    id: Identifier
    timestamp: int = Field(ge=0, le=2**63 - 1)
    source: Short
    destination: Short
    account: Short | None
    protocol: Short | None
    outcome: Short | None
    origin: Short
    time_kind: TimeKind | None = None
    available_at: int | None = Field(default=None, ge=0)
    source_ref: Short | None = None

    @model_validator(mode="after")
    def normalize_clock(self):
        if self.time_kind == "elapsed" or (self.time_kind is None and self.origin == "LANL replay"):
            self.time_kind = "lanl_elapsed_seconds"
        if self.time_kind is None:
            raise ValueError("An explicit event clock is required")
        return self


class _Alert(_Strict):
    id: Identifier
    event_id: Identifier
    title: Short
    reason: Note
    source: Short
    destination: Short
    timestamp: int = Field(ge=0, le=2**63 - 1)
    origin: Short
    time_kind: TimeKind | None = None
    detector: Short | None = None
    score: float | None = None
    threshold: float | None = None
    evidence_event_ids: list[Identifier] = Field(default_factory=list, max_length=128)


_DDL = (
    """CREATE TABLE IF NOT EXISTS ops_events (
        id TEXT PRIMARY KEY, timestamp INTEGER NOT NULL, source TEXT NOT NULL,
        destination TEXT NOT NULL, account TEXT, protocol TEXT, outcome TEXT,
        origin TEXT NOT NULL, time_kind TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS ops_alerts (
        id TEXT PRIMARY KEY, event_id TEXT NOT NULL REFERENCES ops_events(id),
        title TEXT NOT NULL, reason TEXT NOT NULL, detector TEXT, score REAL, threshold REAL)""",
    """CREATE TABLE IF NOT EXISTS ops_evidence (
        alert_id TEXT NOT NULL REFERENCES ops_alerts(id),
        event_id TEXT NOT NULL REFERENCES ops_events(id), PRIMARY KEY(alert_id,event_id))""",
    """CREATE TABLE IF NOT EXISTS ops_reviews (
        id INTEGER PRIMARY KEY, alert_id TEXT NOT NULL REFERENCES ops_alerts(id),
        revision INTEGER NOT NULL CHECK(revision > 0),
        status TEXT NOT NULL CHECK(status IN ('open','in_review','escalated','closed')),
        note TEXT NOT NULL, assignee TEXT NOT NULL, created_at TEXT NOT NULL,
        UNIQUE(alert_id,revision))""",
    "CREATE INDEX IF NOT EXISTS ops_alert_event ON ops_alerts(event_id)",
    "CREATE INDEX IF NOT EXISTS ops_evt_src ON ops_events(source,timestamp)",
    "CREATE INDEX IF NOT EXISTS ops_evt_dst ON ops_events(destination,timestamp)",
)
_ALERT_VIEW = """SELECT a.*, e.source, e.destination, e.timestamp, e.origin, e.time_kind,
    coalesce(r.status,'open') AS status, coalesce(r.assignee,'') AS assignee,
    coalesce(r.revision,0) AS revision FROM ops_alerts a JOIN ops_events e ON e.id=a.event_id
    LEFT JOIN ops_reviews r ON r.id=(
        SELECT id FROM ops_reviews WHERE alert_id=a.id ORDER BY revision DESC LIMIT 1)"""
_HISTORY = """SELECT r.*, a.title FROM ops_reviews r JOIN ops_alerts a ON a.id=r.alert_id"""


@contextmanager
def _transaction(path: Path, *, write: bool = False) -> Iterator[sqlite3.Connection]:
    with closing(sqlite3.connect(path, timeout=8)) as conn, conn:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield conn


def _schema(conn: sqlite3.Connection) -> None:
    for statement in _DDL:
        conn.execute(statement)
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(ops_events)")}
    if "available_at" not in columns:
        conn.execute("ALTER TABLE ops_events ADD COLUMN available_at INTEGER")
    if "source_ref" not in columns:
        conn.execute("ALTER TABLE ops_events ADD COLUMN source_ref TEXT")


def _rows(conn: sqlite3.Connection, query: str, *args: Any) -> list[Row]:
    return [dict(row) for row in conn.execute(query, args)]


def _insert_immutable(conn: sqlite3.Connection, table: str, record: Row) -> int:
    # Only internal schema-defined table/column names are interpolated.
    fields = ",".join(record)
    previous = conn.execute(f"SELECT {fields} FROM {table} WHERE id=?", (record["id"],)).fetchone()
    if previous is not None:
        if dict(previous) != record:
            raise ValueError(f"Conflicting evidence for existing ID: {record['id']}")
        return 0
    marks = ",".join("?" for _ in record)
    conn.execute(f"INSERT INTO {table} ({fields}) VALUES ({marks})", tuple(record.values()))
    return 1


def _append(conn: sqlite3.Connection, events: list[Row], alerts: list[Row]) -> dict[str, int]:
    added = {"events": 0, "alerts": 0}
    for incoming in events:
        row = _Event.model_validate(incoming).model_dump()
        added["events"] += _insert_immutable(conn, "ops_events", row)
    for incoming in alerts:
        case = _Alert.model_validate(incoming)
        evidence_ids = sorted({case.event_id, *case.evidence_event_ids})
        marks = ",".join("?" for _ in evidence_ids)
        records = {r["id"]: r for r in conn.execute(
            f"SELECT * FROM ops_events WHERE id IN ({marks})", evidence_ids)}
        if len(records) != len(evidence_ids):
            raise ValueError("An alert references missing evidence")
        event = records[case.event_id]
        if any(getattr(case, key) != event[key] for key in
               ("source", "destination", "timestamp", "origin")):
            raise ValueError("Alert identity does not match its primary event")
        clock = "lanl_elapsed_seconds" if case.time_kind == "elapsed" else case.time_kind
        if clock and clock != event["time_kind"]:
            raise ValueError("Alert clock does not match its primary event")
        if any(r["origin"] != event["origin"] or r["time_kind"] != event["time_kind"]
               for r in records.values()):
            raise ValueError("Alert evidence cannot cross sources or clocks")
        record = case.model_dump(include={"id", "event_id", "title", "reason", "detector",
                                          "score", "threshold"})
        inserted = _insert_immutable(conn, "ops_alerts", record)
        if inserted:
            conn.executemany("INSERT INTO ops_evidence(alert_id,event_id) VALUES (?,?)",
                             [(case.id, eid) for eid in evidence_ids])
        else:
            saved = conn.execute("SELECT event_id FROM ops_evidence WHERE alert_id=? "
                                 "ORDER BY event_id", (case.id,))
            if [row[0] for row in saved] != evidence_ids:
                raise ValueError("An existing alert's evidence cannot be replaced")
        added["alerts"] += inserted
    return added


def append_ops_evidence(db: Path, events: list[Row], alerts: list[Row]) -> dict[str, int]:
    """Append one atomic batch. Identical repeats are safe; ID conflicts never overwrite."""
    db = Path(db)
    db.parent.mkdir(parents=True, exist_ok=True)
    with _transaction(db, write=True) as conn:
        _schema(conn)
        return _append(conn, events, alerts)


def _import_legacy(conn: sqlite3.Connection, legacy_db: Path | None) -> None:
    if not legacy_db or not legacy_db.is_file():
        return
    uri = legacy_db.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as old:
        if not old.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND "
                           "name='analyst_reviews'").fetchone():
            return
        rows = old.execute("SELECT case_id, revision, status, note, timestamp FROM analyst_reviews "
                           "WHERE run_id=? ORDER BY id", (_LEGACY_RUN,))
        eligible = {r[0] for r in conn.execute(
            "SELECT a.id FROM ops_alerts a JOIN ops_events e ON a.event_id=e.id "
            "WHERE a.id=e.id AND e.origin='LANL replay' AND NOT EXISTS "
            "(SELECT 1 FROM ops_reviews r WHERE r.alert_id=a.id)")}
        for case_id, revision, status, note, timestamp in rows:
            if case_id in eligible:
                conn.execute("INSERT INTO ops_reviews(alert_id,revision,status,note,assignee,"
                             "created_at) VALUES(?,?,?,?,?,?)",
                             (case_id, revision, "closed" if status == "benign" else status,
                              note, "", timestamp))


def _initialize(db: Path, seed: Path, legacy_db: Path | None) -> None:
    payload = json.loads(seed.read_text(encoding="utf-8"))
    if (payload.get("schema") != 1 or not isinstance(payload.get("events"), list)
            or not isinstance(payload.get("alerts"), list)):
        raise ValueError("Unsupported operational seed format")
    db.parent.mkdir(parents=True, exist_ok=True)
    with _transaction(db, write=True) as conn:
        if conn.execute("SELECT 1 FROM sqlite_master WHERE name='pilot_state'").fetchone():
            raise ValueError("A pilot journal cannot be opened in demo mode")
        _schema(conn)
        _append(conn, payload["events"], payload["alerts"])
        _import_legacy(conn, legacy_db)


def require_local_origin(request: Request) -> None:
    """Allow mutations only from a loopback peer with the exact local browser origin."""
    origins, hosts = request.headers.getlist("origin"), request.headers.getlist("host")
    scheme = request.scope["scheme"]
    if request.client and len(origins) == len(hosts) == 1 and scheme in {"http", "https"}:
        try:
            authority = hosts[0].lower()
            hostname = request.url.hostname
            if (ip_address(request.client.host).is_loopback
                    and hostname in {"localhost", "127.0.0.1", "::1"}
                    and authority in {hostname, f"{hostname}:{request.url.port}",
                                      "[::1]", f"[::1]:{request.url.port}"}
                    and origins[0].lower() == f"{scheme}://{authority}"):
                return
        except ValueError:
            pass
    raise HTTPException(403, "Updates require a same-origin loopback request")


def _detail(conn: sqlite3.Connection, alert_id: str) -> Row:
    cases = _rows(conn, _ALERT_VIEW + " WHERE a.id=?", alert_id)
    if not cases:
        raise HTTPException(404, "Alert not found")
    evidence = _rows(conn, "SELECT e.* FROM ops_evidence l JOIN ops_events e ON e.id=l.event_id "
                     "WHERE l.alert_id=? ORDER BY e.timestamp,e.id", alert_id)
    history = _rows(conn, _HISTORY + " WHERE r.alert_id=? ORDER BY r.revision", alert_id)
    case = cases[0]
    # A directed join of recorded case events, not a route search. The evidence primary
    # key already makes IDs unique; the query orders candidate predecessors by time.
    window = 3600
    earlier = [e["id"] for e in evidence
               if e["id"] != case["event_id"] and e["origin"] == case["origin"]
               and e["time_kind"] == case["time_kind"] and e["destination"] == case["source"]
               and 0 < case["timestamp"] - e["timestamp"] <= window
               and len({e["source"], case["source"], case["destination"]}) == 3]
    return {"alert": case, "events": evidence, "history": history,
            "sequence_context": {"initial_access": "unknown", "window_seconds": window,
                                 "trigger_event_id": case["event_id"],
                                 "predecessor_event_ids": earlier}}


def _origins(conn: sqlite3.Connection) -> list[str]:
    return [r[0] for r in conn.execute("SELECT DISTINCT origin FROM ops_events ORDER BY origin")]


def _workspace(conn: sqlite3.Connection, origin: str | None) -> Row:
    condition = " WHERE e.origin=?" if origin is not None else ""
    args = (origin,) if origin is not None else ()
    alerts = _rows(conn, _ALERT_VIEW + condition + " ORDER BY e.time_kind DESC,e.timestamp DESC,"
                   "a.id", *args)
    links = _rows(conn, "SELECT source,destination,count(*) AS event_count,0 AS alert_count "
                  "FROM ops_events e" + condition + " GROUP BY source,destination "
                  "ORDER BY source,destination", *args)
    pairs = {(link["source"], link["destination"]): link for link in links}
    hosts = {}
    summary = dict(alerts=len(alerts), open=0, in_review=0, escalated=0, closed=0,
                   events=0, links=len(links), hosts=0)
    for alert in alerts:
        summary[alert["status"]] += 1
        pairs[alert["source"], alert["destination"]]["alert_count"] += 1
    for link in links:
        summary["events"] += link["event_count"]
        for host_id in {link["source"], link["destination"]}:
            host = hosts.setdefault(host_id, dict(id=host_id, event_count=0, alert_count=0))
            for key in ("event_count", "alert_count"):
                host[key] += link[key]
    summary["hosts"] = len(hosts)
    activity = _rows(conn, _HISTORY + " JOIN ops_events e ON e.id=a.event_id" + condition
                     + " ORDER BY r.id DESC LIMIT 100", *args)
    return {"alerts": alerts, "hosts": [hosts[h] for h in sorted(hosts)], "links": links,
            "activity": activity, "summary": summary, "origin": origin, "origins": _origins(conn)}


def _reply(body: Row, **headers: str) -> JSONResponse:
    return JSONResponse(body, headers={"Cache-Control": "no-store", **headers})


def create_ops_router(db: Path, seed: Path | None, legacy_db: Path | None = None) -> APIRouter:
    """Create the local workspace API and import its packaged evidence at app startup."""
    db = Path(db).resolve()
    pilot = seed is None
    if legacy_db is not None and db == Path(legacy_db).resolve():
        raise ValueError("The operational DB must be separate from the legacy review journal")

    @asynccontextmanager
    async def lifespan(_):
        if seed is not None:
            _initialize(db, seed, legacy_db)
        yield

    router = APIRouter(prefix="/api/ops", lifespan=lifespan)

    @router.get("/workspace")
    def workspace(origin: str | None = None):
        with _transaction(db) as conn:
            body = _workspace(conn, origin)
            if pilot:
                body["mode"] = "pilot"
            return _reply(body)

    @router.get("/alerts/{alert_id}")
    def case(alert_id: str):
        with _transaction(db) as conn:
            return _reply(_detail(conn, alert_id))

    @router.get("/alerts/{alert_id}/export")
    def export(alert_id: str):
        with _transaction(db) as conn:
            detail = _detail(conn, alert_id)
            if pilot:
                for revision in detail["history"]:
                    revision["note"] = "[omitted from pilot export]"
            filename = f"tracepoint-{quote(alert_id, safe='')}.json"
            return _reply(detail, **{"Content-Disposition": f'attachment; filename="{filename}"'})

    @router.post("/alerts/{alert_id}/review")
    def review(alert_id: str, update: _Review, request: Request):
        require_local_origin(request)
        with _transaction(db, write=True) as conn:
            cases = _rows(conn, _ALERT_VIEW + " WHERE a.id=?", alert_id)
            if not cases:
                raise HTTPException(404, "Alert not found")
            if update.expected_revision != cases[0]["revision"]:
                raise HTTPException(409, "Alert changed; reload its history before saving")
            conn.execute("INSERT INTO ops_reviews(alert_id,revision,status,note,assignee,"
                         "created_at) VALUES(?,?,?,?,?,?)",
                         (alert_id, update.expected_revision + 1, update.status, update.note,
                          update.assignee, datetime.now(UTC).isoformat()))
            return _reply(_detail(conn, alert_id))

    @router.get("/hosts/{host_id}")
    def host(host_id: str, origin: str | None = None):
        with _transaction(db) as conn:
            condition = " WHERE (e.source=? OR e.destination=?)"
            args = [host_id, host_id]
            if origin is not None:
                condition += " AND e.origin=?"
                args.append(origin)
            events = _rows(conn, "SELECT e.* FROM ops_events e" + condition +
                           " ORDER BY e.time_kind DESC,e.timestamp DESC,e.id", *args)
            if not events:
                raise HTTPException(404, "Host not found")
            alerts = _rows(conn, _ALERT_VIEW + condition + " ORDER BY e.time_kind DESC,"
                           "e.timestamp DESC,a.id", *args)
            info = {"id": host_id, "event_count": len(events), "alert_count": len(alerts)}
            return _reply({"host": info, "events": events, "alerts": alerts,
                           "origin": origin, "origins": _origins(conn)})

    return router
