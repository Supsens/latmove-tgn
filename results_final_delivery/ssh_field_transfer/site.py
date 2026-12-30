"""Bounded range access to published Zenodo auth/YAML members only; no extraction to disk."""

import concurrent.futures
import datetime as dt
import gzip
import hashlib
import io
import ipaddress
import json
import re
import zipfile
from collections import Counter
from pathlib import Path, PurePosixPath

import httpx
import yaml

SIZES = {"x": 2135289, "y": 390765762}
BASE = "https://zenodo.org/api/records/20001206/files/organization-{}.zip/content"


class RemoteZip(io.RawIOBase):
    def __init__(self, site, client):
        self.length, self.pos, self.client = SIZES[site], 0, client
        self.url = BASE.format(site)
        self.bytes_read = 0

    def seek(self, pos, whence=0):
        dest = (0, self.pos, self.length)[whence] + pos
        if not 0 <= dest <= self.length:
            raise ValueError("invalid ZIP range")
        self.pos = dest
        return dest

    def tell(self):
        return self.pos

    def seekable(self):
        return True

    def read(self, n=-1):
        size = self.length - self.pos
        if n != -1:
            size = min(n, size)
        if size == 0:
            return b""
        if not 0 < size <= 16 * 1024**2 or self.bytes_read + size > 64 * 1024**2:
            raise ValueError("remote ZIP size cap")
        end = self.pos + size - 1
        selector = f"{self.pos}-{end}"
        with self.client.stream(
            "GET",
            self.url,
            params={"range": selector},
            headers={"Range": "bytes=" + selector, "Accept-Encoding": "identity"},
        ) as response:
            if (
                response.status_code != 206
                or response.headers.get("content-range") != f"bytes {selector}/{self.length}"
            ):
                raise ValueError(
                    f"publisher did not honor requested byte range ({response.status_code})"
                )
            data = bytearray()
            for block in response.iter_bytes(chunk_size=64 * 1024):
                data.extend(block)
                if len(data) > size:
                    raise ValueError("remote range exceeds limit")
        if len(data) != size:
            raise ValueError("short remote range")
        self.pos, self.bytes_read = end + 1, self.bytes_read + size
        return bytes(data)


def member_kind(name):
    normalized = PurePosixPath(name.replace("\\", "/"))
    if "__MACOSX" in normalized.parts or normalized.name.startswith("._"):
        return None
    if re.fullmatch(r"auth\.log(?:\.\d+)?(?:\.gz)?", normalized.name, re.I):
        return "auth"
    if normalized.suffix.lower() in (".yaml", ".yml"):
        return "rules"
    return None


LINE = re.compile(
    r"^(?P<time>\d{4}-\d{2}-\d{2}[T ][^ ]+|[A-Z][a-z]{2} +\d+ \d+:\d+:\d+) "
    r"(?P<host>[^\s:]+) sshd(?:-session)?\[\d+\]: (?P<out>Accepted|Failed) "
    r"(?:password|publickey|keyboard-interactive(?:/pam)?|none|hostbased|gssapi-with-mic) "
    r"for .+? from (?P<src>[^ ]+) port \d+(?: |$)"
)


def parse(line, *, year=2025):
    match = LINE.match(line)
    if not match:
        return None
    try:
        addr = ipaddress.ip_address(match["src"])
        if addr.is_unspecified:
            return None
        stamp = match["time"]
        if not stamp[:1].isdigit():
            # Both documented case dates lie in 2025, no year boundary permitted.
            date = dt.datetime.strptime(str(year) + " " + stamp, "%Y %b %d %H:%M:%S")
        else:
            date = dt.datetime.fromisoformat(stamp)
        date = date if date.tzinfo else date.replace(tzinfo=dt.UTC)
        stamp = int(date.timestamp())
    except ValueError:
        return None
    return stamp, str(addr), match["host"], match["out"] == "Accepted"


def assess(which):
    import polars as pl

    from scripts.frozen_shadow_models import score_frame

    with httpx.Client(timeout=40, transport=httpx.HTTPTransport(retries=2)) as client:
        remote = RemoteZip(which, client)
        with zipfile.ZipFile(remote) as archive:
            items = archive.infolist()
            (label_member,) = [i for i in items if member_kind(i.filename) == "rules"]
            data = archive.read(label_member)
            rules = yaml.safe_load(data)
            tag = hashlib.sha256(data).hexdigest()
            # Only the publisher's auth-specific rule family; the other directives describe
            # web requests and post-auth commands. None is used as independent truth.
            auth_rules = [
                r["filter"]
                for r in rules
                if r["id"]
                in {
                    "bruteforce_login_server_attempt",
                    "bruteforce_login_success",
                    "ssh_login_success",
                }
            ]
            receipts, events, aliases, seen = [], [], {}, set()
            counts = Counter()
            for item in sorted(items, key=lambda i: i.filename):
                if member_kind(item.filename) != "auth":
                    continue
                if item.file_size > 128 * 1024**2:
                    raise ValueError("member exceeds cap")
                blob = archive.read(item)
                basename = PurePosixPath(item.filename).name
                receipts.append(
                    {
                        "name": basename,
                        "size": len(blob),
                        "sha256": hashlib.sha256(blob).hexdigest(),
                    }
                )
                stream = (
                    gzip.GzipFile(fileobj=io.BytesIO(blob))
                    if basename.endswith(".gz")
                    else io.BytesIO(blob)
                )
                nbytes = 0
                with stream:
                    while raw := stream.readline(65537):
                        nbytes += len(raw)
                        if nbytes > 160 * 1024**2 or len(raw) > 65536:
                            raise ValueError("expanded auth log limit")
                        counts["auth_log_lines"] += 1
                        if b"Accepted " not in raw and b"Failed " not in raw:
                            continue
                        text = raw.decode("utf-8", errors="replace").rstrip("\r\n")
                        values = parse(text)
                        if values is None:
                            counts["outcome_text_without_eligible_structure"] += 1
                            continue
                        stamp, src, dst, success = values
                        identity = hashlib.sha256(text.encode()).digest()
                        if identity in seen:
                            counts["duplicates"] += 1
                            continue
                        seen.add(identity)
                        src, dst = (aliases.setdefault(s, len(aliases)) for s in (src, dst))
                        # Case-insensitive literal all-term document matching is used for
                        # descriptive target audit only; not a model feature or incident label.
                        low = text.casefold()
                        match = any(
                            all(term.casefold() in low for term in terms) for terms in auth_rules
                        )
                        counts["publisher_auth_rule_match"] += int(match)
                        counts["successful" if success else "failed"] += 1
                        events.append((stamp, src, dst, success))
            events.sort(key=lambda e: e[0])
            limit = min(100_000, len(events))
            while 0 < limit < len(events) and events[limit - 1][0] == events[limit][0]:
                limit -= 1
            chosen = events[:limit]
            queues = {}
            if chosen:
                frame = pl.DataFrame(
                    [(t, str(a), str(b), "SSH", "Network", ok) for t, a, b, ok in chosen],
                    schema=[
                        "timestamp",
                        "source_host",
                        "destination_host",
                        "authentication_type",
                        "logon_type",
                        "success",
                    ],
                    orient="row",
                )
                _, flags = score_frame(frame)
                queues = {k: int(v.sum()) for k, v in flags.items()}
            receipt = {
                "site": which,
                "source": "https://zenodo.org/records/20001206",
                "archive_bytes": remote.length,
                "range_bytes": remote.bytes_read,
                "yaml_sha256": tag,
                "auth_members": receipts,
                "counts": dict(counts),
                "eligible_events": len(events),
                "scored": limit,
                "timestamp_groups_scored": len({e[0] for e in chosen}),
                "hosts_scored": len({h for e in chosen for h in e[1:3]}),
                "source_hosts_scored": len({e[1] for e in chosen}),
                "destination_hosts_scored": len({e[2] for e in chosen}),
                "threshold_flags": queues,
                "classification_ranks": None,
                "reason": (
                    "Publisher SSH rules depend on acceptance/failure text; "
                    "no independent ground truth for lateral movement."
                ),
            }
            return receipt


def inventory(which):
    with httpx.Client(timeout=25) as client:
        remote = RemoteZip(which, client)
        with zipfile.ZipFile(remote) as archive:
            info = archive.infolist()
            kinds = Counter(member_kind(i.filename) for i in info)
            candidates = [i for i in info if member_kind(i.filename)]
            print(
                which,
                dict(kinds),
                [(PurePosixPath(i.filename).name, i.file_size) for i in candidates][:100],
            )
            for i in candidates:
                if member_kind(i.filename) != "rules" or i.file_size > 500000:
                    continue
                contents = archive.read(i)
                obj = yaml.safe_load(contents)
                print(
                    which,
                    "rule shape",
                    type(obj).__name__,
                    "digest",
                    hashlib.sha256(contents).hexdigest(),
                )
                if isinstance(obj, dict):
                    print(
                        "key/shape",
                        [
                            (
                                str(k),
                                type(v).__name__,
                                list(v[0])
                                if isinstance(v, list) and v and isinstance(v[0], dict)
                                else None,
                            )
                            for k, v in obj.items()
                        ],
                    )
                elif isinstance(obj, list):
                    print(
                        "rule keys",
                        [list(v) if isinstance(v, dict) else type(v).__name__ for v in obj[:1]],
                    )
                    for rule in obj:
                        filt = rule["filter"]
                        shape = (
                            list(filt)
                            if isinstance(filt, dict)
                            else [
                                (type(v).__name__, list(v) if isinstance(v, dict) else None)
                                for v in filt[:2]
                            ]
                        )
                        body = str(filt).lower()
                        print(
                            which,
                            rule["id"],
                            rule["ground_truth_label"],
                            rule["sensitivity"],
                            shape,
                            [
                                w
                                for w in (
                                    "sshd",
                                    "auth",
                                    "password",
                                    "failed",
                                    "accepted",
                                    " from ",
                                    "port",
                                    "http",
                                    "path",
                                    "access.log",
                                    "error.log",
                                    "syslog",
                                )
                                if w in body
                            ],
                        )
            print(which, "range bytes", remote.bytes_read)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--inventory", action="store_true")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.inventory:
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(inventory, ("x", "y")))
    else:
        if not args.out or args.out.exists():
            parser.error("provide a fresh aggregate output directory")
        args.out.mkdir()
        for which in ("x", "y"):
            evidence = assess(which)
            (args.out / f"site-{which}.json").write_text(json.dumps(evidence, indent=2) + "\n")
            print(
                which,
                "eligible/scored",
                evidence["eligible_events"],
                evidence["scored"],
                "queues",
                evidence["threshold_flags"],
                flush=True,
            )
