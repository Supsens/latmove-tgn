"""Score a bounded, already-pseudonymized authentication stream without starting Tracepoint."""

import argparse
import ctypes
import hashlib
import json
import math
import os
import re
import stat
import sys
import tempfile
from importlib import import_module
from pathlib import Path

import polars as pl

ROOT = Path(__file__).resolve().parents[1]
PORTABLE = (ROOT / "engine/python.exe").is_file() and (ROOT / "shadow_runtime/network.py").is_file()
DEFAULT_BUNDLE = (ROOT / "artifacts/shadow/model" if PORTABLE else
                  ROOT / "results_final_delivery/supervised_temporal_shadow_v1/model")
# Hash normalized text so a normal Windows Git checkout can use CRLF or LF.
DEFAULT_METADATA_SHA256 = "a0374fa772534798154524c303e1332d7e84bd02d4838802a4935980907abf8b"
PUBLIC_DEMO = ROOT / "artifacts/shadow/demo.jsonl"
PUBLIC_DEMO_SHA256 = "13ccf5d3e78fa4b02f677b9f9ed11c1bc9bf811a7cb2439bf631eb0158a14f82"
ARCHIVED_TRAIN_SHA256 = "38b5833a82ebf96405b63435dadeef2c222265656d370a8ea21f2fefbd6a5f52"
MAX_INPUT_BYTES = 8 * 1024 * 1024
MAX_LINE_BYTES = 2048
MAX_EVENTS = 25_000
MODEL_COLUMNS = (
    "timestamp", "source_host", "destination_host", "authentication_type", "logon_type", "success",
)
FIELDS = frozenset((*MODEL_COLUMNS, "clock", "stream_id", "event_id"))
AUTH = {
    "?", "Kerberos", "NTLM", "Negotiate", "Setuid", "Wave", "SSH",
    "MICROSOFT_AUTHENTICATION_PACKAGE_V1_0", "NETWARE_AUTHENTICATION_PACKAGE_V1_0",
}
LOGON = {
    "?", "Network", "Interactive", "CachedInteractive", "NetworkCleartext", "RemoteInteractive",
    "Batch", "NewCredentials", "Service", "Unlock",
}
ALIASES = {
    key: re.compile(prefix + "-[0-9a-f]{16,64}")
    for key, prefix in (
        ("event_id", "e"), ("source_host", "h"), ("destination_host", "h"), ("stream_id", "s"),
    )
}


class InputError(ValueError):
    """Expected validation failure with no input values in its message."""


def local_path(path: Path, *, output: bool = False) -> Path:
    if str(path).replace("\\", "/").startswith("//"):
        raise InputError("only local filesystem paths are supported")
    full = Path(os.path.abspath(path))
    if sys.platform == "win32" and ctypes.windll.kernel32.GetDriveTypeW(full.anchor) != 3:
        raise InputError("use a local fixed drive")
    if output and any(p.lower().startswith(("onedrive", "dropbox", "google drive", "icloud"))
                      for p in full.parts):
        raise InputError("use a private, non-synced destination")
    for part in (*reversed(full.parents), full):
        if part.is_symlink() or (os.name == "nt" and part.exists() and
                getattr(part.lstat(), "st_reparse_tag", None) == stat.IO_REPARSE_TAG_MOUNT_POINT):
            raise InputError("links and junctions are not supported")
    return full


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise InputError("duplicate JSON key")
        result[key] = value
    return result


def read_stream(path: Path) -> tuple[list[str], pl.DataFrame]:
    path = local_path(path)
    if not stat.S_ISREG(path.stat().st_mode):
        raise InputError("input must be a regular file")
    event_ids: list[str] = []
    seen: set[str] = set()
    model_rows = []
    clock_source = None
    previous = -1
    total = 0
    with path.open("rb") as handle:
        if os.fstat(handle.fileno()).st_size > MAX_INPUT_BYTES:
            raise InputError("input size exceeds limit")
        while raw := handle.readline(MAX_LINE_BYTES + 1):
            total += len(raw)
            if total > MAX_INPUT_BYTES or len(raw) > MAX_LINE_BYTES or len(seen) >= MAX_EVENTS:
                raise InputError("input exceeds file, row or event count limit")
            number = len(event_ids) + 1
            try:
                row = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object)
            except InputError:
                raise
            except (UnicodeError, ValueError, RecursionError):
                raise InputError(f"line {number}: invalid UTF-8 JSON object") from None
            if not isinstance(row, dict) or row.keys() != FIELDS:
                raise InputError(f"line {number}: unexpected or missing fields")
            if any(type(row[k]) is not str or not pattern.fullmatch(row[k])
                   for k, pattern in ALIASES.items()):
                raise InputError(f"line {number}: invalid pseudonym")
            for key, allowed in (
                ("clock", {"unix_s", "relative_s"}), ("authentication_type", AUTH),
                ("logon_type", LOGON),
            ):
                if type(row[key]) is not str or row[key] not in allowed:
                    raise InputError(f"line {number}: invalid clock or categorical value")
            timestamp = row["timestamp"]
            if type(timestamp) is not int or not 0 <= timestamp <= 4_102_444_800:
                raise InputError(f"line {number}: timestamp must be a supported integer second")
            if type(row["success"]) is not bool:
                raise InputError(f"line {number}: success must be a JSON boolean")
            sample_source = (row["clock"], row["stream_id"])
            if clock_source is not None and clock_source != sample_source:
                raise InputError(f"line {number}: mixed clocks or streams")
            clock_source = sample_source
            if timestamp < previous or row["event_id"] in seen:
                raise InputError(f"line {number}: out-of-order time or duplicate event ID")
            event_ids.append(row["event_id"])
            seen.add(row["event_id"])
            previous = timestamp
            model_rows.append({key: row[key] for key in MODEL_COLUMNS})
    if not event_ids:
        raise InputError("input stream is empty")
    return event_ids, pl.DataFrame(model_rows)


def publish_new(stage: Path, destination: Path) -> None:
    """An OS no-replace operation, including the existing-empty-directory case."""
    if os.name == "nt":
        stage.rename(destination)
        return
    libc = ctypes.CDLL(None, use_errno=True)
    if sys.platform.startswith("linux") and hasattr(libc, "renameat2"):
        status = libc.renameat2(-100, os.fsencode(stage), -100, os.fsencode(destination), 1)
    elif sys.platform == "darwin" and hasattr(libc, "renamex_np"):
        status = libc.renamex_np(os.fsencode(stage), os.fsencode(destination), 4)
    else:
        raise InputError("platform lacks a supported atomic, no-replace directory rename")
    if status:
        kind = ctypes.get_errno()
        raise OSError(kind, os.strerror(kind))


def digest(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def score(frame: pl.DataFrame, bundle: Path):
    bundle = local_path(bundle)
    if not bundle.is_dir():
        raise InputError("frozen model directory is unavailable")
    for name in ("model.json", "weights.npz"):
        if not local_path(bundle / name).is_file():
            raise InputError("frozen model file is unavailable")
    model_meta = bundle / "model.json"
    if model_meta.stat().st_size > 256 * 1024:
        raise InputError("model metadata exceeds size limit")
    meta_bytes = model_meta.read_bytes()
    metadata_digest = hashlib.sha256(meta_bytes).hexdigest()
    normalized_meta = hashlib.sha256(meta_bytes.replace(b"\r\n", b"\n")).hexdigest()
    if bundle == DEFAULT_BUNDLE and normalized_meta != DEFAULT_METADATA_SHA256:
        raise InputError("default model metadata differs from the pinned release")
    if __package__ in (None, ""):
        sys.path.insert(0, str(ROOT))
    import torch

    torch.set_num_threads(2)
    network = import_module("shadow_runtime.network" if PORTABLE else
                            "results_final_delivery.supervised_temporal_shadow.network")
    detector = network.load_detector(bundle)
    if digest(bundle / "model.json") != metadata_digest:
        raise InputError("model metadata changed while it was loaded")
    scores, flags = network.score_events(detector, frame)
    if len(scores) != frame.height or len(flags) != frame.height:
        raise RuntimeError("incomplete scoring")
    if not all(math.isfinite(float(v)) for v in scores):
        raise RuntimeError("non-finite model output")
    summary = {
        "format": "tracepoint-local-shadow-v1", "state_initialization": "cold",
        "events": frame.height, "timestamp_groups": frame["timestamp"].n_unique(),
        "flags": sum(bool(v) for v in flags), "model_sha256": detector.metadata["model_sha256"],
        "model_metadata_sha256": metadata_digest,
        "model_origin": "pinned release" if bundle == DEFAULT_BUNDLE else "operator-supplied",
        "threshold": float(detector.metadata["threshold"]),
        "threshold_semantics": detector.metadata["threshold_semantics"],
        "interpretation": "Unadjudicated model flags; not incidents or detection metrics.",
    }
    return scores, flags, summary


def demo(bundle: Path) -> dict:
    if PUBLIC_DEMO.stat().st_size > 65536:
        raise InputError("archived demo exceeds size limit")
    contents = PUBLIC_DEMO.read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(contents).hexdigest() != PUBLIC_DEMO_SHA256:
        raise InputError("archived demo differs from the pinned public projection")
    _, frame = read_stream(PUBLIC_DEMO)
    _, _, summary = score(frame, bundle)
    summary["purpose"] = "historical LANL training-slice replay; not incident validation"
    summary["archive_sha256"] = ARCHIVED_TRAIN_SHA256
    summary["demo_sha256_lf"] = PUBLIC_DEMO_SHA256
    return summary


def run(source: Path, destination: Path, bundle: Path = DEFAULT_BUNDLE) -> dict:
    destination = local_path(destination, output=True)
    if destination.exists() or not destination.parent.is_dir():
        raise InputError("destination must be a new directory inside an existing private directory")
    event_ids, frame = read_stream(source)
    scores, flags, summary = score(frame, bundle)
    with tempfile.TemporaryDirectory(dir=destination.parent, prefix=".shadow-stage-") as temporary:
        stage = Path(temporary) / "complete"
        stage.mkdir(mode=0o700)
        with (stage / "scores.jsonl").open("x", encoding="utf-8", newline="\n") as out:
            for event_id, value, flag in zip(event_ids, scores, flags, strict=True):
                record = {"event_id": event_id, "score": float(value), "flag": bool(flag)}
                out.write(json.dumps(record, allow_nan=False, separators=(",", ":")) + "\n")
        (stage / "summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n",
                                           encoding="utf-8")
        publish_new(stage, destination)
    return summary


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", type=Path, help="authorized, pseudonymized JSONL file")
    parser.add_argument("output", nargs="?", type=Path, help="fresh private local directory")
    parser.add_argument("--demo", action="store_true", help="aggregate-only archived LANL replay")
    parser.add_argument("--bundle", type=Path, default=DEFAULT_BUNDLE, help="trusted frozen bundle")
    args = parser.parse_args(argv)
    try:
        if args.demo:
            if args.input is not None or args.output is not None:
                raise InputError("--demo takes no input or output path")
            print(json.dumps(demo(args.bundle), indent=2, allow_nan=False))
            return 0
        if args.input is None or args.output is None:
            raise InputError("use --demo or supply both an input file and a fresh destination")
        summary = run(args.input, args.output, args.bundle)
    except InputError as exc:
        print(f"shadow scoring refused: {exc}", file=sys.stderr)
        return 2
    except Exception:
        # Paths, identifiers, model internals and record values never enter CLI errors.
        print("shadow scoring failed: verify input permissions, model integrity and destination",
              file=sys.stderr)
        return 1
    print(f"Shadow-scored {summary['events']} events; {summary['flags']} unadjudicated flags.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
