"""Content-based identities including uncommitted source and adapter changes."""

import hashlib
import json
from pathlib import Path


def digest_json(value: object) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


def source_identity(root: Path) -> dict:
    paths = []
    for directory in ("src/latmove_tgn", "cloud/star_v3", "cloud/phase2", "third_party"):
        paths.extend((root / directory).rglob("*.py"))
    paths.extend(root / name for name in ("pyproject.toml", "uv.lock") if (root / name).exists())
    files = {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
             for p in sorted(paths)}
    return {"sha256": digest_json(files), "files": files}


ABLATIONS = {
    "tgn": {},
    "tgn_no_memory": {"use_memory": False},
    "tgn_no_time": {"use_time_encoding": False},
    "tgn_no_edge_features": {"use_edge_features": False},
}


def expert_identity(source_hash, dataset_hash, name, seed, hp, epochs):
    return digest_json({"source": source_hash, "dataset": dataset_hash, "name": name,
                        "seed": seed, "hp": hp, "epochs": epochs, "patience": 3,
                        "flags": ABLATIONS[name]})
