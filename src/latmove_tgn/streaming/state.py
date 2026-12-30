"""Weights-free runtime snapshots; tensors load with PyTorch's restricted loader."""

import io
from collections import Counter, defaultdict, deque

import torch


def dump_state(bundle) -> bytes:
    model, features = bundle.model, bundle.features
    runtime = {name: getattr(model, name) for name in (
        "node_to_index", "memory", "last_update", "observed_event_ids", "last_timestamp")}
    runtime["recent_neighbors"] = dict(model.recent_neighbors)
    feature = {name: dict(getattr(features, name)) for name in (
        "pair_counts", "pair_last_seen", "source_last_seen", "destination_last_seen",
        "source_total", "source_failures")}
    for name in ("source_recent", "destination_recent"):
        feature[name] = {key: list(value) for key, value in getattr(features, name).items()}
    feature.update(last_timestamp=features.last_timestamp, total_events=features.total_events)
    output = io.BytesIO()
    torch.save({"schema": "runtime-v1", "bundle_hash": bundle.bundle_hash,
                "model": runtime, "features": feature}, output)
    return output.getvalue()


def restore_state(bundle, raw: bytes):
    payload = torch.load(io.BytesIO(raw), map_location="cpu", weights_only=True)
    if payload["schema"] != "runtime-v1" or payload["bundle_hash"] != bundle.bundle_hash:
        raise ValueError("runtime snapshot does not match bundle/schema")
    model = payload["model"]
    model["recent_neighbors"] = defaultdict(list, model["recent_neighbors"])
    bundle.model.__dict__.update(model)
    feature = payload["features"]
    for name in ("pair_counts", "source_total", "source_failures"):
        feature[name] = Counter(feature[name])
    for name in ("source_recent", "destination_recent"):
        feature[name] = defaultdict(
            deque, {key: deque(value) for key, value in feature[name].items()})
    bundle.features.__dict__.update(feature)
