import hashlib

import pytest
import torch

from latmove_tgn.api.live_schemas import LiveEvent
from latmove_tgn.features.causal_features import FEATURE_NAMES
from latmove_tgn.models.tgn import TGNScorer, _TGNNetwork
from latmove_tgn.streaming.bundle import BundleManifest


def write_fixed_bundle(directory):
    """Fixed arithmetic fixture, explicitly untrained. Never an efficacy result."""
    directory.mkdir()
    scorer = TGNScorer(seed=42, hidden_dim=4)
    scorer.feature_dim = len(FEATURE_NAMES)
    scorer.network = _TGNNetwork(scorer.feature_dim, scorer.hidden_dim)
    with torch.no_grad():
        for parameter in scorer.network.parameters():
            parameter.copy_(torch.linspace(-.08, .12, parameter.numel()).reshape(parameter.shape))
    scorer.save(directory / "model.pt")
    manifest = BundleManifest(
        model_name="tgn",
        weights_sha256=hashlib.sha256((directory / "model.pt").read_bytes()).hexdigest(),
        feature_names=list(FEATURE_NAMES), feature_mean=[0.] * len(FEATURE_NAMES),
        feature_std=[1.] * len(FEATURE_NAMES), authentication_types={"SSH": 1},
        logon_types={"RemoteInteractive": 1}, threshold=.4, threshold_semantics="strict",
        threshold_provenance="fixed arithmetic fixture; not selected on data",
        training_provenance="UNTRAINED FIXTURE", warm_up_events=2)
    (directory / "bundle.json").write_text(manifest.model_dump_json())
    return directory


@pytest.fixture
def bundle_dir(tmp_path):
    return write_fixed_bundle(tmp_path / "bundle")


@pytest.fixture
def event_factory():
    def event(identity="a", at=990_000_000, **kwargs):
        return LiveEvent.model_validate({
            "environment_id": "lab", "producer_id": "wazuh", "external_event_id": identity,
            "event_time_us": at, "timestamp_resolution_us": 1_000_000,
            "clock_provenance": "fixture-UTC", "source_host": "host-a",
            "destination_host": "host-b", "user": "user-a", "authentication_type": "SSH",
            "logon_type": "RemoteInteractive", "outcome": "success",
            "connector_version": "fixture-v1",
            "original_event_ref": f"fixture:{identity}", **kwargs})
    return event
