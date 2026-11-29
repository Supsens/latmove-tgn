"""Strict immutable authentication-only TGN bundle, with fresh environment state."""

import hashlib
import json
from pathlib import Path
from typing import Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, model_validator

from latmove_tgn.features.causal_features import (
    FEATURE_NAMES,
    CausalFeatureState,
    FeatureVocabulary,
)
from latmove_tgn.models.tgn import TGNScorer

FEATURE_SCHEMA = "causal-auth-v1-seconds"


class BundleManifest(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    format: Literal["auth-bundle-v1"] = "auth-bundle-v1"
    model_name: Literal["tgn", "tgn_no_memory", "tgn_no_time", "tgn_no_edge_features"]
    weights_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    feature_schema: Literal["causal-auth-v1-seconds"] = FEATURE_SCHEMA
    feature_names: list[str]
    feature_mean: list[float]
    feature_std: list[float]
    authentication_types: dict[str, int]
    logon_types: dict[str, int]
    unknown_category_id: Literal[0] = 0
    window_seconds: int = Field(default=3600, gt=0)
    threshold: float = Field(ge=0, le=1)
    threshold_semantics: Literal["inclusive", "strict"]
    threshold_provenance: str = Field(min_length=1)
    training_provenance: str = Field(min_length=1)
    warm_up_events: int = Field(ge=0)
    initialization: Literal["fresh-environment"] = "fresh-environment"

    @model_validator(mode="after")
    def compatible(self):
        if self.feature_names != list(FEATURE_NAMES):
            raise ValueError("unsupported feature order/schema; flow columns are not auth-only")
        if (len(self.feature_mean) != len(FEATURE_NAMES)
                or len(self.feature_std) != len(FEATURE_NAMES)):
            raise ValueError("scaling dimensions do not match feature schema")
        if any(value <= 0 for value in self.feature_std):
            raise ValueError("feature standard deviations must be positive")
        for vocabulary in (self.authentication_types, self.logon_types):
            if any(value < 1 for value in vocabulary.values()):
                raise ValueError("vocabulary IDs must reserve zero for unknown categories")
            if len(set(vocabulary.values())) != len(vocabulary):
                raise ValueError("vocabulary IDs must be unique")
        return self


class InferenceBundle:
    def __init__(self, directory: Path):
        raw = (directory / "bundle.json").read_bytes()
        self.manifest = BundleManifest.model_validate_json(raw)
        weights = directory / "model.pt"
        if hashlib.sha256(weights.read_bytes()).hexdigest() != self.manifest.weights_sha256:
            raise ValueError("bundle weight hash mismatch")
        canonical = json.dumps(self.manifest.model_dump(), sort_keys=True, separators=(",", ":"))
        self.bundle_hash = hashlib.sha256(canonical.encode()).hexdigest()
        self.model = TGNScorer.load(weights)
        expected = {"memory": True, "time_encoding": True, "edge_features": True}
        disabled = {"tgn_no_memory": "memory", "tgn_no_time": "time_encoding",
                    "tgn_no_edge_features": "edge_features"}.get(self.manifest.model_name)
        if disabled:
            expected[disabled] = False
        if self.model.ablation_flags != expected or self.model.feature_dim != len(FEATURE_NAMES):
            raise ValueError("checkpoint flags/dimensions do not match bundle")
        self.model.reset_state()
        self.model.node_to_index.clear()
        for parameter in self.model.network.parameters():
            parameter.requires_grad_(False)
        self.features = CausalFeatureState(FeatureVocabulary(
            self.manifest.authentication_types, self.manifest.logon_types),
            window_seconds=self.manifest.window_seconds)
        self.mean = np.asarray(self.manifest.feature_mean)
        self.std = np.asarray(self.manifest.feature_std)
