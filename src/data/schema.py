"""Event schema for LANL auth + flows temporal graph."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

AUTH_COLS = (
    "time",
    "src_user",
    "dst_user",
    "src",
    "dst",
    "auth_type",
    "logon_type",
    "orientation",
    "outcome",
)
FLOW_COLS = (
    "time",
    "duration",
    "src",
    "src_port",
    "dst",
    "dst_port",
    "protocol",
    "pkts",
    "bytes",
)
REDTEAM_COLS = ("time", "user", "src", "dst")

KIND_AUTH: Final[int] = 0
KIND_FLOW: Final[int] = 1

# edge feature layout
# [kind, log1p(bytes), log1p(duration), protocol_norm, success, dst_port_wellknown]
FEAT_DIM: Final[int] = 6


@dataclass(frozen=True)
class Event:
    t: int
    src: str
    dst: str
    kind: int
    feat: tuple[float, ...]
    y: int
