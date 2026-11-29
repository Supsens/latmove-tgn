"""Single-owner SQLite journal, atomic timestamp commits, and durable decision outbox."""

import hashlib
import json
import sqlite3
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import cast

import numpy as np

from latmove_tgn.api.live_schemas import LiveDecision, LiveEvent
from latmove_tgn.contracts import AuthEvent, EventBatch
from latmove_tgn.models.base import ModelBatch
from latmove_tgn.streaming.bundle import InferenceBundle
from latmove_tgn.streaming.state import dump_state, restore_state


class IngestError(ValueError):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class InferenceEvent:
    """Unlabelled adapter for the score/observe interface; never sent to training."""

    event_id: int
    timestamp: float
    source_user: str
    source_host: str
    destination_host: str
    authentication_type: str
    logon_type: str
    success: bool


class StreamEngine:
    def __init__(self, database: Path, bundle: InferenceBundle, environment: str,
                 *, lateness_seconds: float = 2, max_events: int = 100_000,
                 max_pending: int = 10_000, max_hosts: int = 10_000,
                 mode: str = "live", clock=time.time):
        if lateness_seconds < 0 or min(max_events, max_pending, max_hosts) <= 0:
            raise ValueError("invalid stream limits")
        if mode not in {"live", "replay", "demonstration"}:
            raise ValueError("invalid stream mode")
        self.bundle, self.environment, self.clock, self.mode = bundle, environment, clock, mode
        self.lateness_us = int(lateness_seconds * 1_000_000)
        self.max_events, self.max_pending, self.max_hosts = max_events, max_pending, max_hosts
        self.lock = threading.RLock()
        database.parent.mkdir(parents=True, exist_ok=True)
        # A separate SQLite exclusive lock is held for the owner's entire lifetime.
        # OS process termination releases it; no stale PID/lease takeover is needed.
        self.owner = sqlite3.connect(str(database) + ".owner", timeout=0, check_same_thread=False)
        try:
            self.owner.execute("BEGIN EXCLUSIVE")
        except sqlite3.OperationalError as error:
            self.owner.close()
            raise RuntimeError("a state-owning worker already holds this journal") from error
        try:
            self.db = sqlite3.connect(database, check_same_thread=False)
            self.db.row_factory = sqlite3.Row
            self.db.execute("PRAGMA journal_mode=WAL")
            self.db.execute("PRAGMA synchronous=FULL")
            self.db.executescript("""
                CREATE TABLE IF NOT EXISTS journal (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    producer TEXT NOT NULL, external_id TEXT NOT NULL,
                    payload TEXT NOT NULL, payload_hash TEXT NOT NULL,
                    event_us INTEGER NOT NULL, received_us INTEGER NOT NULL,
                    status TEXT NOT NULL, reason TEXT,
                    UNIQUE(producer, external_id));
                CREATE INDEX IF NOT EXISTS pending_time ON journal(status,event_us);
                CREATE TABLE IF NOT EXISTS outbox (
                    sequence INTEGER PRIMARY KEY, event_id INTEGER UNIQUE NOT NULL,
                    payload TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS outbox_trail ON outbox(
                    json_extract(payload,'$.destination_host'), sequence DESC)
                    WHERE json_extract(payload,'$.is_alert')=1;
                CREATE TABLE IF NOT EXISTS state (
                    singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                    identity TEXT NOT NULL, epoch TEXT NOT NULL,
                    finalized_us INTEGER NOT NULL, sequence INTEGER NOT NULL,
                    snapshot BLOB NOT NULL);
            """)
            identity = json.dumps({"schema": "stream-v1", "environment": environment,
                                   "bundle_hash": bundle.bundle_hash, "mode": mode,
                                   "lateness_us": self.lateness_us}, sort_keys=True)
            row = self.db.execute("SELECT * FROM state").fetchone()
            if row is None:
                with self.db:
                    self.db.execute("INSERT INTO state VALUES (1,?,?, -1,0,?)",
                                    (identity, str(uuid.uuid4()), dump_state(bundle)))
            elif row["identity"] != identity:
                raise ValueError("journal environment/bundle/mode/ordering policy mismatch")
            self._recover()
            self.failure: str | None = None
        except BaseException:
            if hasattr(self, "db"):
                self.db.close()
            self.owner.close()
            raise

    def _recover(self):
        row = self.db.execute("SELECT * FROM state").fetchone()
        restore_state(self.bundle, row["snapshot"])
        self.epoch = row["epoch"]
        self.finalized_us, self.sequence = row["finalized_us"], row["sequence"]

    def close(self):
        with self.lock:
            self.db.close()
            self.owner.close()

    def ingest(self, event: LiveEvent) -> dict:
        return self.ingest_batch([event])[0]

    def ingest_batch(self, events: list[LiveEvent]) -> list[dict]:
        """Journal one nonempty timestamp group atomically; finalize via process_ready()."""
        if not events or len({event.event_time_us for event in events}) != 1:
            raise IngestError(422, "events must have one common timestamp")
        if len({(event.producer_id, event.external_event_id) for event in events}) != len(events):
            raise IngestError(422, "event IDs within a group must be distinct per producer")
        if any(event.environment_id != self.environment for event in events):
            raise IngestError(403, "environment does not match this worker")

        receipts: list[dict] = []
        with self.lock, self.db:
            received = int(self.clock() * 1_000_000)
            total: int | None = None
            pending = 0
            for event in events:
                payload = event.model_dump_json()
                digest = hashlib.sha256(payload.encode()).hexdigest()
                prior = self.db.execute("SELECT * FROM journal WHERE producer=? AND external_id=?",
                                        (event.producer_id, event.external_event_id)).fetchone()
                if prior:
                    if prior["payload_hash"] != digest:
                        raise IngestError(409, "external event ID reused with different content")
                    receipts.append({"event_id": prior["id"], "status": prior["status"],
                                     "duplicate": True})
                    continue
                if self.failure:
                    raise IngestError(503, "scoring worker failed; inspect health and restart")
                if total is None:
                    counts = dict(self.db.execute(
                        "SELECT status,count(*) FROM journal GROUP BY status"))
                    total, pending = sum(counts.values()), counts.get("pending", 0)
                if total >= self.max_events or pending >= self.max_pending:
                    raise IngestError(503, "journal/queue capacity reached; no event was accepted")
                if event.event_time_us > received + 60_000_000:
                    raise IngestError(422, "event clock exceeds the 60-second future-skew limit")
                status, reason = "pending", None
                if event.event_time_us <= self.finalized_us:
                    status, reason = "quarantined", "timestamp group already finalized"
                elif event.outcome == "unknown":
                    status, reason = "unscored", "authentication outcome unavailable"
                cursor = self.db.execute(
                    "INSERT INTO journal(producer,external_id,payload,payload_hash,event_us,"
                    "received_us,status,reason) VALUES (?,?,?,?,?,?,?,?)",
                    (event.producer_id, event.external_event_id, payload, digest,
                     event.event_time_us, received, status, reason))
                total += 1
                pending += int(status == "pending")
                receipts.append({"event_id": cursor.lastrowid, "status": status,
                                 "duplicate": False, "reason": reason})
        return receipts

    def process_ready(self) -> int:
        """A timestamp closes at event watermark or after an idle allowance.

        Arrivals at a closed timestamp are quarantined, including equal timestamps.
        Future wall-clock arrivals are bounded at ingestion. State/outbox commit
        together; a failed pre-commit group is restored from the previous snapshot.
        """
        with self.lock:
            if self.failure:
                return 0
            bounds = self.db.execute(
                "SELECT max(event_us),max(received_us) FROM journal "
                "WHERE status='pending'").fetchone()
            if bounds[0] is None:
                return 0
            now = int(self.clock() * 1_000_000)
            watermark = bounds[0] - self.lateness_us
            if now - bounds[1] >= self.lateness_us:
                watermark = bounds[0]
            timestamps = [row[0] for row in self.db.execute(
                "SELECT DISTINCT event_us FROM journal WHERE status='pending' AND event_us<=? "
                "ORDER BY event_us", (watermark,))]
            processed = 0
            for timestamp in timestamps:
                rows = self.db.execute(
                    "SELECT * FROM journal WHERE status='pending' AND event_us=? "
                    "ORDER BY producer,external_id", (timestamp,)).fetchall()
                try:
                    processed += self._commit_group(rows, timestamp)
                except Exception as error:
                    self._recover()
                    self.failure = f"{type(error).__name__}: {error}"
                    raise
            return processed

    def _commit_group(self, rows, timestamp):
        events = [LiveEvent.model_validate_json(row["payload"]) for row in rows]
        hosts = {host for event in events for host in (event.source_host, event.destination_host)}
        if len(hosts | self.bundle.model.node_to_index.keys()) > self.max_hosts:
            with self.db:
                self.db.executemany("UPDATE journal SET status='unscored',reason=? WHERE id=?",
                                    [("host capacity exceeded", row["id"]) for row in rows])
                self.db.execute("UPDATE state SET finalized_us=? WHERE singleton=1", (timestamp,))
            self.finalized_us = timestamp
            return 0
        # The existing scorer accepts the event interface, and never reads labels.
        # Keep sub-second seconds for model deltas; persist exact integer microseconds.
        batch = EventBatch(tuple(cast(AuthEvent, InferenceEvent(
            row["id"], timestamp / 1_000_000, event.user or "", event.source_host,
            event.destination_host, event.authentication_type or "", event.logon_type or "",
            event.outcome == "success")) for row, event in zip(rows, events, strict=True)))
        started = time.perf_counter()
        raw = self.bundle.features.transform(batch)
        model_batch = ModelBatch(batch, (raw - self.bundle.mean) / self.bundle.std)
        scores = np.asarray(self.bundle.model.score_before_observe(model_batch))
        if scores.shape != (len(rows),) or not np.isfinite(scores).all() or (
                (scores < 0) | (scores > 1)).any():
            raise ValueError("scorer returned invalid scores")
        elapsed = (time.perf_counter() - started) * 1000
        manifest = self.bundle.manifest
        warm = self.bundle.features.total_events < manifest.warm_up_events
        decisions = []
        for offset, (row, event, score) in enumerate(zip(rows, events, scores, strict=True), 1):
            alert = (score >= manifest.threshold if manifest.threshold_semantics == "inclusive"
                     else score > manifest.threshold)
            evidence = [row["id"]]
            if alert:
                # Only already committed, earlier-time alert edges can support a trail.
                # These are graph-context links, not inferred scenario/attack labels.
                previous = self.db.execute(
                    "SELECT payload FROM outbox WHERE json_extract(payload,'$.is_alert')=1 "
                    "AND json_extract(payload,'$.destination_host')=? "
                    "AND json_extract(payload,'$.event_time_us')<? "
                    "AND json_extract(payload,'$.event_time_us')>=? ORDER BY sequence DESC LIMIT 1",
                    (event.source_host, timestamp, timestamp - 3_600_000_000)).fetchone()
                if previous:
                    evidence = json.loads(previous[0])["evidence_event_ids"][-7:] + evidence
            decisions.append(LiveDecision(
                event_id=row["id"], environment_id=self.environment,
                processing_sequence=self.sequence + offset, state_epoch=self.epoch,
                model_name=manifest.model_name, bundle_hash=self.bundle.bundle_hash,
                event_time_us=timestamp, received_time_us=row["received_us"],
                source_host=event.source_host, destination_host=event.destination_host,
                anomaly_score=float(score), threshold=manifest.threshold,
                threshold_semantics=manifest.threshold_semantics,
                is_alert=bool(alert), warm_up=warm,
                missing_fields=[name for name in ("user", "authentication_type", "logon_type")
                                if not getattr(event, name)],
                unknown_categories=[name for name, vocabulary in (
                    ("authentication_type", manifest.authentication_types),
                    ("logon_type", manifest.logon_types))
                    if getattr(event, name) and getattr(event, name) not in vocabulary],
                evidence_event_ids=evidence, scoring_latency_ms=elapsed,
                receive_to_decision_ms=max(0, self.clock() * 1000 - row["received_us"] / 1000),
                original_event_ref=event.original_event_ref, original_record=event.original_record))
        self._fault("after_score")
        self.bundle.model.observe(model_batch)
        self.bundle.features.observe(batch)
        self._fault("after_observe")
        snapshot = dump_state(self.bundle)
        with self.db:
            for decision in decisions:
                self.db.execute("INSERT INTO outbox VALUES (?,?,?)", (
                    decision.processing_sequence, decision.event_id, decision.model_dump_json()))
                self.db.execute("UPDATE journal SET status='scored' WHERE id=?",
                                (decision.event_id,))
            self.db.execute("UPDATE state SET finalized_us=?,sequence=?,snapshot=? "
                            "WHERE singleton=1",
                            (timestamp, self.sequence + len(rows), snapshot))
            self._fault("before_commit")
        self.finalized_us, self.sequence = timestamp, self.sequence + len(rows)
        self._fault("after_commit")
        return len(rows)

    def _fault(self, stage: str):
        """Fault-injection seam for recovery verification (no production behavior)."""

    def decisions(self, after: int = 0, limit: int = 200, alerts_only: bool = False):
        with self.lock:
            clause = "AND json_extract(payload,'$.is_alert')=1" if alerts_only else ""
            return [json.loads(row[0]) for row in self.db.execute(
                f"SELECT payload FROM outbox WHERE sequence>? {clause} ORDER BY sequence LIMIT ?",
                (after, min(max(limit, 1), 1000)))]

    def health(self):
        with self.lock:
            counts = dict(self.db.execute("SELECT status,count(*) FROM journal GROUP BY status"))
            oldest = self.db.execute(
                "SELECT min(received_us) FROM journal WHERE status='pending'").fetchone()[0]
            latest = self.db.execute("SELECT max(received_us) FROM journal").fetchone()[0]
            return {"ready": self.failure is None, "failure": self.failure,
                    "environment_id": self.environment, "mode": self.mode,
                    "model_name": self.bundle.manifest.model_name,
                    "bundle_hash": self.bundle.bundle_hash,
                    "state_epoch": self.epoch, "processing_sequence": self.sequence,
                    "counts": counts, "warm_up": (
                        self.bundle.features.total_events < self.bundle.manifest.warm_up_events),
                    "oldest_pending_age_ms": (
                        0 if oldest is None else max(0, self.clock() * 1000 - oldest / 1000)),
                    "last_receive_time_us": latest, "lateness_ms": self.lateness_us / 1000,
                    "capacity_events": self.max_events, "capacity_hosts": self.max_hosts}
