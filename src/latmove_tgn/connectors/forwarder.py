"""Durable Wazuh archive tailer with retry, rename rotation and local rejection log.

Run on the manager. Retain uncompressed rotated files until the durable cursor
has moved past them. Copy-truncate and missing unread generations fail explicitly.
"""

import argparse
import hashlib
import json
import logging
import os
import sqlite3
import time
import uuid
from pathlib import Path

import httpx

from latmove_tgn.connectors.wazuh import UnsupportedRecord, normalize


class ArchiveForwarder:
    def __init__(self, archive: Path, journal: Path, url: str, token: str,
                 environment: str, producer: str, *, client=None, host_aliases=None):
        self.archive, self.url, self.token = archive, url.rstrip("/"), token
        self.environment, self.producer = environment, producer
        self.host_aliases = host_aliases or {}
        journal.parent.mkdir(parents=True, exist_ok=True)
        self.owner = sqlite3.connect(str(journal) + ".owner", timeout=0)
        try:
            self.owner.execute("BEGIN EXCLUSIVE")
        except sqlite3.OperationalError:
            self.owner.close()
            raise RuntimeError("a forwarder already owns this cursor") from None
        self.db = sqlite3.connect(journal)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS cursor (
              id INTEGER PRIMARY KEY CHECK(id=1), identity TEXT NOT NULL,
              device INTEGER, inode INTEGER, generation TEXT, offset INTEGER, anchor TEXT);
            CREATE TABLE IF NOT EXISTS rejected (
              generation TEXT, offset INTEGER, reason TEXT, record TEXT,
              PRIMARY KEY(generation,offset));
        """)
        identity = [str(archive.resolve()), self.url, environment, producer]
        if self.host_aliases:
            identity.append(self.host_aliases)
        self.identity = json.dumps(identity, sort_keys=True)
        row = self.db.execute("SELECT identity FROM cursor").fetchone()
        if row and row[0] != self.identity:
            self.close()
            raise ValueError("cursor configuration mismatch")
        self.client = client or httpx.Client(timeout=10)
        self.owns_client = client is None
        self.handle = None

    def close(self):
        if getattr(self, "handle", None):
            self.handle.close()
        if getattr(self, "owns_client", False):
            self.client.close()
        self.db.close()
        self.owner.close()

    def _open(self):
        row = self.db.execute("SELECT device,inode,generation,offset,anchor FROM cursor").fetchone()
        if row is None:
            handle = self.archive.open("rb")
            stat = os.fstat(handle.fileno())
            with self.db:
                self.db.execute("INSERT INTO cursor VALUES (1,?,?,?,?,0,?)", (
                    self.identity, stat.st_dev, stat.st_ino, str(uuid.uuid4()), ""))
        else:
            device, inode, _, offset, anchor = row
            paths = [self.archive, *self.archive.parent.iterdir()]
            candidate = next((p for p in paths if p.is_file()
                              and (p.stat().st_dev, p.stat().st_ino) == (device, inode)), None)
            if candidate is None:
                raise RuntimeError(
                    "unread archive generation missing; restore rotated file before resume")
            handle = candidate.open("rb")
            if os.fstat(handle.fileno()).st_size < offset:
                handle.close()
                raise RuntimeError("copy-truncate detected; reconcile cursor explicitly")
            handle.seek(max(0, offset - 256))
            if anchor and hashlib.sha256(handle.read(min(offset, 256))).hexdigest() != anchor:
                handle.close()
                raise RuntimeError("archive content at saved offset changed")
            handle.seek(offset)
        self.handle = handle

    def step(self) -> bool:
        if self.handle is None:
            self._open()
        handle = self.handle
        offset = handle.tell()
        if os.fstat(handle.fileno()).st_size < offset:
            raise RuntimeError("copy-truncate detected")
        anchor = self.db.execute("SELECT anchor FROM cursor").fetchone()[0]
        if anchor:
            handle.seek(max(0, offset - 256))
            current = hashlib.sha256(handle.read(min(offset, 256))).hexdigest()
            handle.seek(offset)
            if current != anchor:
                raise RuntimeError("archive changed at saved offset (possible copy-truncate)")
        line = handle.readline(1_048_577)
        if len(line) > 1_048_576:
            handle.seek(offset)
            raise RuntimeError("archive record exceeds 1 MiB")
        if not line or not line.endswith(b"\n"):
            handle.seek(offset)
            if not line and self.archive.exists():
                current, active = os.fstat(handle.fileno()), self.archive.stat()
                if (current.st_dev, current.st_ino) != (active.st_dev, active.st_ino):
                    handle.close()
                    self.handle = None
                    # Old generation has been fully drained and acknowledged.
                    with self.db:
                        self.db.execute("DELETE FROM cursor")
                    self._open()
                    return True
            return False
        end = handle.tell()
        generation = self.db.execute("SELECT generation FROM cursor").fetchone()[0]
        rejection = None
        try:
            event = normalize(json.loads(line), environment=self.environment,
                              producer=self.producer, fallback_id=f"{generation}:{offset}",
                              host_aliases=self.host_aliases)
        except UnsupportedRecord:
            event = None
        except (ValueError, TypeError, AttributeError) as error:
            event, rejection = None, str(error)
        if event is not None:
            try:
                response = self.client.post(self.url + "/live/events", json=event.model_dump(),
                                            headers={"Authorization": f"Bearer {self.token}"})
                if response.status_code in {409, 422}:
                    rejection = f"ingestion {response.status_code}: {response.text[:1024]}"
                else:
                    response.raise_for_status()
            except httpx.HTTPError:
                handle.seek(offset)
                raise
        handle.seek(max(0, end - 256))
        anchor = hashlib.sha256(handle.read(min(end, 256))).hexdigest()
        handle.seek(end)
        with self.db:
            if rejection:
                self.db.execute("INSERT OR REPLACE INTO rejected VALUES (?,?,?,?)", (
                    generation, offset, rejection, line[:8192].decode("utf-8", errors="replace")))
            self.db.execute("UPDATE cursor SET offset=?,anchor=? WHERE id=1", (end, anchor))
        return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path,
                        default=Path("/var/ossec/logs/archives/archives.json"))
    parser.add_argument("--cursor", type=Path, required=True)
    parser.add_argument("--url", required=True)
    parser.add_argument("--environment", required=True)
    parser.add_argument("--producer", required=True)
    parser.add_argument("--host-map", type=Path,
                        help="JSON deployment roster mapping IPs/aliases to canonical hosts")
    args = parser.parse_args()
    forwarder = ArchiveForwarder(args.archive, args.cursor, args.url,
                                 os.environ["LATMOVE_WRITE_TOKEN"], args.environment, args.producer,
                                 host_aliases=json.loads(args.host_map.read_text())
                                 if args.host_map else None)
    delay = 1
    try:
        while True:
            try:
                active = forwarder.step()
                delay = 1
                if not active:
                    time.sleep(.2)
            except httpx.HTTPError as error:
                logging.warning("delivery failed; cursor retained: %s", error)
                time.sleep(delay)
                delay = min(delay * 2, 30)
    finally:
        forwarder.close()


if __name__ == "__main__":
    main()
