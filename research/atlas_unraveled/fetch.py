"""Read only the fourteen pinned public authentication text exports, one at a time."""

import argparse
import hashlib
import json
import re
import tempfile
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

HERE = Path(__file__).resolve().parent
SOURCES = "648bf79b446b25d27e902ab64b994e462e956a5bbdac3967482da2b6034e8988"
API = "https://gitlab.com/api/v4/projects/35594914/repository"
NAMES = {
    "auth": r"[0-9_]+-auth_labeled",
    "windows": r"[0-9_]+-windows-securityevents(?:-ansible|-user)?_labeled\.csv",
}


def check(ok, detail):
    if not ok:
        raise ValueError(detail)


def sha(body):
    return hashlib.sha256(body).hexdigest()


def manifest():
    raw = (HERE / "sources.json").read_bytes()
    check(sha(raw) == SOURCES, "Fixed source manifest changed")
    return json.loads(raw)


def private(folder):
    path = folder.resolve()
    check(
        path.parent == Path(tempfile.gettempdir()).resolve()
        and path.name.startswith("tracepoint-atlas-unraveled-"),
        "Use an isolated temporary directory called tracepoint-atlas-unraveled-...",
    )
    return path


def verified(body, expected):
    check(len(body) == expected["byte_count"], "Source length")
    git = hashlib.sha1(f"blob {len(body)}\0".encode() + body).hexdigest()
    check(git == expected["git_blob"] and sha(body) == expected["sha256"], "Source digests")
    return body


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def get(path, params, maximum):
    request = Request(
        API + path + "?" + urlencode(params),
        headers={"User-Agent": "Tracepoint-Atlas-research/1.0", "Accept-Encoding": "identity"},
    )
    try:
        with build_opener(NoRedirect).open(request, timeout=120) as reply:
            check(reply.status == 200, "Incomplete HTTP response")
            check(
                reply.headers.get("Content-Encoding", "identity") == "identity", "Encoded response"
            )
            check(not reply.headers.get("X-Next-Page"), "Inventory pagination")
            body = reply.read(maximum + 1)
            check(len(body) <= maximum, "Maximum response exceeded")
            if reply.headers.get("RateLimit-Remaining") == "0":
                raise SystemExit(
                    f"Rate limit reached. Reset {reply.headers.get('RateLimit-Reset')}"
                )
            return body
    except HTTPError as exc:
        info = {
            k: v for k, v in exc.headers.items() if "limit" in k.lower() or "retry" in k.lower()
        }
        raise SystemExit(f"Publisher HTTP {exc.code}. Stopped. {info}") from None


def inventory(spec):
    lookup = {}
    for kind, pattern in NAMES.items():
        params = dict(ref=spec["commit"], path=f"data/host-logs/{kind}", per_page=100)
        entries = json.loads(get("/tree", params, 1 << 20))
        for e in entries:
            if re.fullmatch(pattern, e["name"]):
                check(
                    e["type"] == "blob" and e["path"] == params["path"] + "/" + e["name"],
                    "Invalid tree",
                )
                lookup[e["id"]] = e["path"]
    check(set(lookup) == {f["git_blob"] for f in spec["files"]}, "Canonical source set changed")
    for f in spec["files"]:
        check(sha(lookup[f["git_blob"]].encode()) == f["path_sha256"], "Publisher path mismatch")
    return lookup


def run(folder):
    directory = private(folder)
    directory.mkdir(exist_ok=True)
    spec = manifest()
    lookup = inventory(spec)
    index = directory / "paths.json"
    if index.exists():
        check(json.loads(index.read_bytes()) == lookup, "Source inventory changed")
    else:
        with index.open("x", encoding="utf-8") as stream:
            json.dump(lookup, stream)
    last_large = 0
    for f in sorted(spec["files"], key=lambda item: item["source"] != "windows"):
        blob = f["git_blob"]
        target = directory / (blob + ".log")
        check(target.resolve().parent == directory, "Invalid temporary path")
        if target.exists():
            verified(target.read_bytes(), f)
            continue
        if f["byte_count"] >= 10_000_000:
            time.sleep(max(0, last_large + 14 - time.monotonic()))
            last_large = time.monotonic()
        print(f"Reading {f['cohort']} part {f['part']}", flush=True)
        body = get(
            "/files/" + quote(lookup[blob], safe="") + "/raw",
            {"ref": spec["commit"]},
            f["byte_count"],
        )
        verified(body, f)
        with target.open("xb") as stream:
            stream.write(body)
        print(f"Verified {len(body):,} bytes", flush=True)
        del body
        time.sleep(1)
    print("Verified all fourteen files.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True)
    run(parser.parse_args().directory)
