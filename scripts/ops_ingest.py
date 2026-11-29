"""Loopback-only authentication intake, with frozen TGN scoring and durable projection."""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
import time
from contextlib import asynccontextmanager
from itertools import groupby
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Literal

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationError,
    field_validator,
    model_validator,
)
from starlette.concurrency import run_in_threadpool

from latmove_tgn.api.live_schemas import LiveEvent
from scripts.ops_store import append_ops_evidence, require_local_origin

if TYPE_CHECKING:
    from latmove_tgn.streaming.engine import StreamEngine

_LOG = logging.getLogger(__name__)
_MAX_BODY = 16 * 1024
_MAX_BATCH_BODY = 2 * 1024 * 1024
_MAX_BATCH_EVENTS = 512
_ENVIRONMENT = "tracepoint-local"
_PRODUCER = "manual-intake"
_ORIGIN = "Local intake"
_RULE = "Repeated authentication failures"
_FAILURE_WINDOW_SECONDS = 300
_FAILURE_COUNT = 3
_MICROSECONDS = 1_000_000
_TEXT = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=128)]


class AuthSubmission(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    event_id: str = Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,95}$")
    source: _TEXT
    destination: _TEXT
    account: _TEXT
    protocol: _TEXT
    logon_type: _TEXT | None = None
    outcome: Literal["success", "failure", "unknown"]
    timestamp: int | None = Field(default=None, ge=0, le=253402300799)

    @field_validator("source", "destination")
    @classmethod
    def resolved_host(cls, value: str) -> str:
        return LiveEvent.resolved_identity(value)

    @field_validator("source", "destination", "account", "protocol", "logon_type")
    @classmethod
    def printable_labels(cls, value: str | None) -> str | None:
        if value is not None and not value.isprintable():
            raise ValueError("Labels must contain printable characters")
        return value


class AuthBatch(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    events: list[AuthSubmission] = Field(min_length=1, max_length=_MAX_BATCH_EVENTS)

    @model_validator(mode="after")
    def one_complete_group(self):
        timestamp = self.events[0].timestamp
        if timestamp is None or any(event.timestamp != timestamp for event in self.events):
            raise ValueError("All events must provide the same Unix-second timestamp")
        if len({event.event_id for event in self.events}) != len(self.events):
            raise ValueError("Event IDs within a batch must be distinct")
        return self


def _local_id(external_id: str) -> str:
    return f"local:{external_id}"


class _Intake:
    def __init__(self, db: Path, bundle: Path):
        self.db = db.resolve()
        self.bundle = bundle.resolve()
        self.journal = self.db.with_name(self.db.name + ".intake.sqlite3")
        self.lock = threading.RLock()
        self.engine: StreamEngine | None = None

    def _engine(self) -> StreamEngine:
        if self.engine is None:
            from latmove_tgn.streaming.bundle import InferenceBundle
            from latmove_tgn.streaming.engine import StreamEngine

            engine = StreamEngine(self.journal, InferenceBundle(self.bundle), _ENVIRONMENT,
                                  lateness_seconds=0)
            try:
                with engine.db:
                    engine.db.execute("""CREATE TABLE IF NOT EXISTS ops_projection_v1 (
                        singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                        last_id INTEGER NOT NULL)""")
                    engine.db.execute("INSERT OR IGNORE INTO ops_projection_v1 VALUES(1,0)")
            except BaseException:
                engine.close()
                raise
            self.engine = engine
        return self.engine

    def close(self) -> None:
        with self.lock:
            if self.engine is not None:
                self.engine.close()
                self.engine = None

    def recover(self) -> None:
        if self.journal.is_file():
            with self.lock:
                self._refresh(self._engine())

    def health(self) -> dict:
        with self.lock:
            ready = (self.bundle / "bundle.json").is_file() and (self.bundle / "model.pt").is_file()
            health = self.engine.health() if self.engine is not None else None
            return {"available": ready and (health is None or health["ready"]),
                    "max_batch_events": _MAX_BATCH_EVENTS,
                    "detector": {"name": "Local TGN", "model": "tgn",
                                 "warm_up": health["warm_up"] if health else None},
                    "rule": {"name": _RULE, "failures": _FAILURE_COUNT,
                             "window_seconds": _FAILURE_WINDOW_SECONDS}}

    def _as_live(
        self, draft: AuthSubmission, previous: sqlite3.Row | None, finalized_us: int,
    ) -> LiveEvent:
        if draft.timestamp is not None:
            timestamp_us = draft.timestamp * _MICROSECONDS
            resolution = _MICROSECONDS
            clock = "Unix seconds supplied by the operator"
        elif previous is not None:
            prior = LiveEvent.model_validate_json(previous["payload"])
            timestamp_us = prior.event_time_us
            resolution = prior.timestamp_resolution_us
            clock = prior.clock_provenance
        else:
            timestamp_us = time.time_ns() // 1000
            # Avoid a tie with the previously finalized timestamp at microsecond precision.
            timestamp_us += int(timestamp_us == finalized_us)
            resolution = 1
            clock = "Local workstation receipt time"
        return LiveEvent(
            environment_id=_ENVIRONMENT, producer_id=_PRODUCER, external_event_id=draft.event_id,
            event_time_us=timestamp_us, timestamp_resolution_us=resolution,
            clock_provenance=clock, source_host=draft.source, destination_host=draft.destination,
            user=draft.account, authentication_type=draft.protocol, logon_type=draft.logon_type,
            outcome=draft.outcome, connector_version="tracepoint-intake-v1",
            original_event_ref=_local_id(draft.event_id),
        )

    def _decision(self, engine: StreamEngine, row: sqlite3.Row) -> dict | None:
        value = engine.db.execute("SELECT payload FROM outbox WHERE event_id=?", (row["id"],))
        record = value.fetchone()
        return json.loads(record[0]) if record else None

    def _record(self, engine: StreamEngine, row: sqlite3.Row) -> tuple[dict, list[dict], dict]:
        payload = LiveEvent.model_validate_json(row["payload"])
        event_id = _local_id(payload.external_event_id)
        event_context = {"timestamp": payload.event_time_us // _MICROSECONDS,
                         "source": payload.source_host, "destination": payload.destination_host,
                         "origin": _ORIGIN, "time_kind": "unix_seconds"}
        event = {"id": event_id, "account": payload.user, "protocol": payload.authentication_type,
                 "outcome": payload.outcome, **event_context}
        decisions = self._decision(engine, row)
        alerts: list[dict] = []

        def alert(suffix: str, title: str, reason: str, detector: str, evidence: list[str],
                  **scores) -> None:
            alerts.append({"id": f"{event_id}:{suffix}", "event_id": event_id, "title": title,
                           "reason": reason, "detector": detector, "evidence_event_ids": evidence,
                           **event_context, **scores})

        if row["status"] == "scored" and payload.outcome == "failure":
            previous = engine.db.execute("""SELECT external_id FROM journal
                WHERE producer=? AND status='scored' AND id<? AND event_us>=? AND event_us<?
                AND json_extract(payload,'$.outcome')='failure'
                AND json_extract(payload,'$.source_host')=?
                AND json_extract(payload,'$.destination_host')=?
                AND json_extract(payload,'$.user')=?
                ORDER BY event_us DESC,external_id LIMIT ?""", (
                _PRODUCER, row["id"], row["event_us"] - _FAILURE_WINDOW_SECONDS * _MICROSECONDS,
                row["event_us"], payload.source_host, payload.destination_host, payload.user,
                _FAILURE_COUNT,
            )).fetchall()
            if len(previous) < _FAILURE_COUNT:
                # This rule runs after StreamEngine has committed the whole group. It can use
                # simultaneous observations without treating them as ordered or as past input
                # to TGN. The smallest ID is only an anchor for a single persisted case.
                peers = engine.db.execute("""SELECT external_id FROM journal
                    WHERE producer=? AND status='scored' AND event_us=?
                    AND json_extract(payload,'$.outcome')='failure'
                    AND json_extract(payload,'$.source_host')=?
                    AND json_extract(payload,'$.destination_host')=?
                    AND json_extract(payload,'$.user')=? ORDER BY external_id LIMIT ?""", (
                    _PRODUCER, row["event_us"], payload.source_host, payload.destination_host,
                    payload.user, _FAILURE_COUNT,
                )).fetchall()
                needed = _FAILURE_COUNT - len(previous)
                if len(peers) >= needed and peers[0][0] == payload.external_event_id:
                    reason = ("Three failed authentications for the same account and host pair "
                              "within five minutes. Review these observations before drawing "
                              "conclusions.")
                    if needed > 1:
                        reason += " Events at the same timestamp are counted without ordering them."
                    support = [*reversed(previous), *peers[1:needed]]
                    alert("failures", _RULE, reason, _RULE, [_local_id(r[0]) for r in support])

        detector: dict = {"name": "Local TGN", "model": engine.bundle.manifest.model_name,
                          "warm_up": None}
        if decisions is not None:
            detector.update(warm_up=decisions["warm_up"], score=decisions["anomaly_score"],
                            threshold=decisions["threshold"])
            if decisions["is_alert"] and not decisions["warm_up"]:
                refs = decisions["evidence_event_ids"]
                marks = ",".join("?" for _ in refs)
                observed = engine.db.execute(
                    f"SELECT external_id FROM journal WHERE id IN ({marks}) ORDER BY id", refs,
                )
                alert("tgn", "Authentication flagged for review",
                      "The local TGN score met the configured threshold after warm-up. "
                      "The flag does not establish compromise.",
                      "Local TGN", [_local_id(r[0]) for r in observed],
                      score=decisions["anomaly_score"], threshold=decisions["threshold"])
        visible = (row["status"] == "scored" or
                   (row["status"] == "unscored" and payload.outcome == "unknown"))
        result = {"event_id": event_id, "status": row["status"], "reason": row["reason"],
                  "visible_in_workspace": visible,
                  "alert_ids": [a["id"] for a in alerts], "detector": detector}
        return event, alerts, result

    def _refresh(self, engine: StreamEngine) -> None:
        if engine.failure:
            raise RuntimeError("Scoring worker failed; restart to restore committed state")
        engine.process_ready()
        cursor = engine.db.execute("SELECT last_id FROM ops_projection_v1").fetchone()[0]
        rows = engine.db.execute("SELECT * FROM journal WHERE id>? ORDER BY id", (cursor,))
        for _, same_time in groupby(rows, key=lambda row: row["event_us"]):
            group = list(same_time)
            if any(row["status"] == "pending" for row in group):
                break
            events, alerts = [], []
            for row in group:
                event, local_alerts, result = self._record(engine, row)
                if result["visible_in_workspace"]:
                    events.append(event)
                    alerts.extend(local_alerts)
            if events:
                append_ops_evidence(self.db, events, alerts)
            # Quarantined and capacity-limited observations stay in the intake journal and
            # receipt with their reason; they must not look like processed graph evidence.
            # The Ops write and the durable cursor are separate. If recovery repeats an already
            # committed projection, append_ops_evidence recognizes the same immutable records.
            with engine.db:
                engine.db.execute("UPDATE ops_projection_v1 SET last_id=? WHERE singleton=1",
                                  (group[-1]["id"],))

    def ingest(self, draft: AuthSubmission) -> dict:
        return self.ingest_batch([draft])[0]

    def ingest_batch(self, drafts: list[AuthSubmission]) -> list[dict]:
        try:
            from latmove_tgn.streaming.engine import IngestError
        except ImportError as exc:
            raise HTTPException(503, "Local scoring runtime unavailable") from exc

        with self.lock:
            try:
                engine = self._engine()
                # Don't accept new writes ahead of an unresolved outbox delivery.
                self._refresh(engine)
                candidates = []
                for draft in drafts:
                    previous = None
                    if draft.timestamp is None:
                        previous = engine.db.execute(
                            "SELECT * FROM journal WHERE producer=? AND external_id=?",
                            (_PRODUCER, draft.event_id),
                        ).fetchone()
                    candidates.append(self._as_live(draft, previous, engine.finalized_us))
                receipts = engine.ingest_batch(candidates)
                self._refresh(engine)
                results = []
                for receipt in receipts:
                    row = engine.db.execute("SELECT * FROM journal WHERE id=?",
                                            (receipt["event_id"],)).fetchone()
                    _, _, result = self._record(engine, row)
                    results.append({**result, "duplicate": receipt["duplicate"]})
                return results
            except IngestError as exc:
                raise HTTPException(exc.status, str(exc)) from exc
            except (ImportError, OSError, RuntimeError, ValueError, sqlite3.Error) as exc:
                _LOG.warning("Local intake unavailable (%s)", type(exc).__name__)
                raise HTTPException(503, "Local scoring or Inbox storage unavailable; "
                                         "retry with the same event ID") from exc


async def _bounded_json(request: Request, limit: int) -> bytearray:
    require_local_origin(request)
    media_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if media_type != "application/json":
        raise HTTPException(415, "Expected application/json")
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > limit:
            raise HTTPException(413, f"Authentication intake exceeds {limit // 1024} KiB")
        raw.extend(chunk)
    return raw


def create_ingest_router(db: Path, bundle: Path) -> APIRouter:
    """Register a local JSON intake; restore an existing journal without touching replay."""
    intake = _Intake(db, bundle)

    @asynccontextmanager
    async def lifespan(_app):
        try:
            await run_in_threadpool(intake.recover)
        except (ImportError, OSError, RuntimeError, ValueError, sqlite3.Error) as exc:
            _LOG.warning("Local intake recovery unavailable (%s)", type(exc).__name__)
        try:
            yield
        finally:
            await run_in_threadpool(intake.close)

    router = APIRouter(prefix="/api/ops/ingest", lifespan=lifespan)

    @router.get("")
    def status(response: Response):
        response.headers["Cache-Control"] = "no-store"
        return intake.health()

    @router.post("")
    async def submit(request: Request, response: Response):
        raw = await _bounded_json(request, _MAX_BODY)
        try:
            draft = AuthSubmission.model_validate_json(raw)
        except ValidationError as exc:
            raise HTTPException(422, "Invalid authentication event") from exc
        response.headers["Cache-Control"] = "no-store"
        return await run_in_threadpool(intake.ingest, draft)

    @router.post("/batch")
    async def submit_group(request: Request, response: Response):
        raw = await _bounded_json(request, _MAX_BATCH_BODY)
        try:
            batch = AuthBatch.model_validate_json(raw)
        except ValidationError as exc:
            raise HTTPException(
                422, f"Expected 1 to {_MAX_BATCH_EVENTS} valid events with distinct IDs "
                     "and one common timestamp",
            ) from exc
        response.headers["Cache-Control"] = "no-store"
        return {"results": await run_in_threadpool(intake.ingest_batch, batch.events)}

    return router
