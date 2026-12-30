"""Deterministic generator for the AuthChain authentication benchmark.

AuthChain is a synthetic, fully reproducible authentication-event dataset with
complete multi-hop path ground truth. Known techniques occupy the training and
validation horizon; unseen techniques appear only after the validation horizon
so a held-out technique can be scored as a genuinely future attack method.
"""

from __future__ import annotations

import hashlib
import json
import random
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

from latmove_tgn.datasets.scenario_adapter import REQUIRED_COLUMNS, ScenarioEvent

BENIGN_TECHNIQUE = "benign"


@dataclass(frozen=True, slots=True)
class TechniqueSpec:
    name: str
    authentication_type: str
    logon_type: str


KNOWN_TECHNIQUES: tuple[TechniqueSpec, ...] = (
    TechniqueSpec("RDP", "NTLM", "RemoteInteractive"),
    TechniqueSpec("SMB", "NTLM", "Network"),
    TechniqueSpec("WinRM", "Kerberos", "Network"),
    TechniqueSpec("PsExec", "NTLM", "Network"),
    TechniqueSpec("ScheduledTask", "Kerberos", "Batch"),
    TechniqueSpec("ServiceInstall", "Negotiate", "Service"),
)

UNSEEN_TECHNIQUES: tuple[TechniqueSpec, ...] = (
    TechniqueSpec("WMI", "Kerberos", "Network"),
    TechniqueSpec("DCOM", "Kerberos", "Network"),
    TechniqueSpec("PassTheHash", "NTLM", "Network"),
    TechniqueSpec("SSH", "Negotiate", "Network"),
)

_WORKSTATIONS = tuple(f"WS-{index:03d}" for index in range(1, 121))
_SERVERS = tuple(f"SRV-{index:02d}" for index in range(1, 41))
_DOMAIN_CONTROLLERS = tuple(f"DC-{index:02d}" for index in range(1, 6))
_HOSTS = _WORKSTATIONS + _SERVERS + _DOMAIN_CONTROLLERS
_USERS = tuple(f"user{index:03d}@corp.example" for index in range(1, 81))
_ADMINS = tuple(f"admin{index:02d}@corp.example" for index in range(1, 13))

_BENIGN_CREDENTIALS = (
    ("Kerberos", "Network"),
    ("NTLM", "Network"),
    ("Negotiate", "Service"),
    ("Kerberos", "Batch"),
    ("NTLM", "RemoteInteractive"),
    ("Negotiate", "Network"),
    ("Kerberos", "Interactive"),
)


@dataclass(frozen=True, slots=True)
class AuthChainSpec:
    seed: int = 2026
    train_end: int = 115_200
    validation_end: int = 147_600
    end_time: int = 172_800
    scenarios_per_technique: int = 30
    benign_events: int = 4_000
    benign_chain_fraction: float = 0.25
    min_hops: int = 2
    max_hops: int = 5
    known_techniques: tuple[TechniqueSpec, ...] = KNOWN_TECHNIQUES
    unseen_techniques: tuple[TechniqueSpec, ...] = UNSEEN_TECHNIQUES

    def __post_init__(self) -> None:
        if not 0 < self.train_end < self.validation_end < self.end_time:
            raise ValueError("horizons must satisfy 0 < train_end < validation_end < end_time")
        if self.min_hops < 2:
            raise ValueError("min_hops must be at least 2")
        if self.max_hops < self.min_hops:
            raise ValueError("max_hops must be greater than or equal to min_hops")
        if self.scenarios_per_technique <= 0:
            raise ValueError("scenarios_per_technique must be positive")
        if self.benign_events < 0:
            raise ValueError("benign_events must be non-negative")
        if not 0.0 <= self.benign_chain_fraction <= 1.0:
            raise ValueError("benign_chain_fraction must be in [0, 1]")
        names = [item.name for item in self.known_techniques + self.unseen_techniques]
        if len(set(names)) != len(names):
            raise ValueError("technique names must be unique")


class _EventBuilder:
    def __init__(self) -> None:
        self._counter = 0
        self.events: list[ScenarioEvent] = []

    def add(
        self,
        *,
        scenario_id: str,
        technique: str,
        timestamp: int,
        source_user: str,
        source_host: str,
        destination_host: str,
        authentication_type: str,
        logon_type: str,
        success: bool,
        is_malicious: bool,
        path_id: str | None,
        path_order: int | None,
    ) -> None:
        self._counter += 1
        self.events.append(
            ScenarioEvent(
                event_id=f"ac-{self._counter:07d}",
                scenario_id=scenario_id,
                technique=technique,
                timestamp=timestamp,
                source_user=source_user,
                source_host=source_host,
                destination_host=destination_host,
                authentication_type=authentication_type,
                logon_type=logon_type,
                success=success,
                is_malicious=is_malicious,
                path_id=path_id,
                path_order=path_order,
            )
        )


def _attack_scenario(
    builder: _EventBuilder,
    rng: random.Random,
    technique: TechniqueSpec,
    scenario_index: int,
    start_time: int,
    spec: AuthChainSpec,
) -> None:
    length = rng.randint(spec.min_hops, spec.max_hops)
    start = rng.choice(_WORKSTATIONS)
    target = rng.choice(_SERVERS)
    pool = [host for host in _HOSTS if host not in (start, target)]
    nodes = [start, *rng.sample(pool, length - 1), target]
    slug = technique.name.lower()
    path_id = f"{slug}-p{scenario_index:04d}"
    scenario_id = f"{slug}-s{scenario_index:04d}"
    user = rng.choice(_ADMINS)
    timestamp = start_time
    for order, (source, destination) in enumerate(pairwise(nodes), start=1):
        timestamp += rng.randint(20, 240)
        success = order < length or rng.random() < 0.8
        builder.add(
            scenario_id=scenario_id,
            technique=technique.name,
            timestamp=timestamp,
            source_user=user,
            source_host=source,
            destination_host=destination,
            authentication_type=technique.authentication_type,
            logon_type=technique.logon_type,
            success=success,
            is_malicious=True,
            path_id=path_id,
            path_order=order,
        )


def _benign_chain(
    builder: _EventBuilder,
    rng: random.Random,
    scenario_index: int,
    start_time: int,
) -> None:
    length = rng.randint(2, 4)
    start = rng.choice(_WORKSTATIONS)
    pool = [host for host in _HOSTS if host != start]
    nodes = [start, *rng.sample(pool, length - 1)]
    user = rng.choice(_USERS)
    authentication_type, logon_type = rng.choice(_BENIGN_CREDENTIALS)
    scenario_id = f"benign-s{scenario_index:05d}"
    timestamp = start_time
    for source, destination in pairwise(nodes):
        timestamp += rng.randint(20, 300)
        builder.add(
            scenario_id=scenario_id,
            technique=BENIGN_TECHNIQUE,
            timestamp=timestamp,
            source_user=user,
            source_host=source,
            destination_host=destination,
            authentication_type=authentication_type,
            logon_type=logon_type,
            success=True,
            is_malicious=False,
            path_id=None,
            path_order=None,
        )


def _benign_event(
    builder: _EventBuilder,
    rng: random.Random,
    index: int,
    timestamp: int,
) -> None:
    source = rng.choice(_WORKSTATIONS)
    destination = rng.choice(_SERVERS + _DOMAIN_CONTROLLERS)
    authentication_type, logon_type = rng.choice(_BENIGN_CREDENTIALS)
    builder.add(
        scenario_id=f"benign-e{index:05d}",
        technique=BENIGN_TECHNIQUE,
        timestamp=timestamp,
        source_user=rng.choice(_USERS),
        source_host=source,
        destination_host=destination,
        authentication_type=authentication_type,
        logon_type=logon_type,
        success=rng.random() > 0.1,
        is_malicious=False,
        path_id=None,
        path_order=None,
    )


def _generate_attacks(
    builder: _EventBuilder,
    rng: random.Random,
    spec: AuthChainSpec,
) -> None:
    train_window = (1_000, spec.train_end - 4_000)
    validation_window = (spec.train_end, spec.validation_end - 4_000)
    unseen_window = (spec.validation_end + 1_000, spec.end_time - 4_000)
    for technique in spec.known_techniques:
        for index in range(spec.scenarios_per_technique):
            window = validation_window if index % 3 == 2 else train_window
            _attack_scenario(
                builder,
                rng,
                technique,
                index,
                rng.randint(*window),
                spec,
            )
    for technique in spec.unseen_techniques:
        for index in range(spec.scenarios_per_technique):
            _attack_scenario(
                builder,
                rng,
                technique,
                index,
                rng.randint(*unseen_window),
                spec,
            )


def _generate_benign(
    builder: _EventBuilder,
    rng: random.Random,
    spec: AuthChainSpec,
) -> None:
    chain_count = int(spec.benign_events * spec.benign_chain_fraction / 3)
    chain_events = 0
    for index in range(chain_count):
        before = len(builder.events)
        _benign_chain(
            builder,
            rng,
            index,
            rng.randint(500, spec.end_time - 4_000),
        )
        chain_events += len(builder.events) - before
    remaining = max(0, spec.benign_events - chain_events)
    for index in range(remaining):
        _benign_event(
            builder,
            rng,
            index,
            rng.randint(500, spec.end_time - 500),
        )


def generate_authchain(spec: AuthChainSpec | None = None) -> tuple[ScenarioEvent, ...]:
    """Return a deterministic, chronologically ordered AuthChain event stream."""

    resolved = spec if spec is not None else AuthChainSpec()
    rng = random.Random(resolved.seed)
    builder = _EventBuilder()
    _generate_attacks(builder, rng, resolved)
    _generate_benign(builder, rng, resolved)
    return tuple(
        sorted(builder.events, key=lambda event: (event.timestamp, event.event_id))
    )


def _render(events: tuple[ScenarioEvent, ...]) -> str:
    lines = [",".join(REQUIRED_COLUMNS)]
    for event in events:
        lines.append(
            ",".join(
                (
                    event.event_id,
                    event.scenario_id,
                    event.technique,
                    str(event.timestamp),
                    event.source_user,
                    event.source_host,
                    event.destination_host,
                    event.authentication_type,
                    event.logon_type,
                    "1" if event.success else "0",
                    "1" if event.is_malicious else "0",
                    event.path_id or "",
                    "" if event.path_order is None else str(event.path_order),
                )
            )
        )
    return "\n".join(lines) + "\n"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def render_digest(events: tuple[ScenarioEvent, ...]) -> str:
    return hashlib.sha256(_render(events).encode("utf-8")).hexdigest()


def write_authchain(events: tuple[ScenarioEvent, ...], path: Path) -> str:
    """Write the CSV contract and return its SHA-256 digest."""

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        handle.write(_render(events))
    return _sha256(path)


def verify_authchain(path: Path, spec: AuthChainSpec | None = None) -> bool:
    """Regenerate from the spec and confirm the file is byte-identical."""

    if not path.exists():
        return False
    return _sha256(path) == render_digest(generate_authchain(spec))


def build_manifest(
    spec: AuthChainSpec,
    events: tuple[ScenarioEvent, ...],
    digest: str,
) -> dict[str, object]:
    technique_counts: dict[str, int] = {}
    for event in events:
        technique_counts[event.technique] = technique_counts.get(event.technique, 0) + 1
    path_ids = {event.path_id for event in events if event.path_id is not None}
    attack_events = sum(1 for event in events if event.is_malicious)
    return {
        "name": "AuthChain",
        "version": "1.0.0",
        "seed": spec.seed,
        "train_end": spec.train_end,
        "validation_end": spec.validation_end,
        "end_time": spec.end_time,
        "min_hops": spec.min_hops,
        "max_hops": spec.max_hops,
        "scenarios_per_technique": spec.scenarios_per_technique,
        "known_techniques": [item.name for item in spec.known_techniques],
        "unseen_techniques": [item.name for item in spec.unseen_techniques],
        "event_count": len(events),
        "attack_event_count": attack_events,
        "benign_event_count": len(events) - attack_events,
        "path_count": len(path_ids),
        "technique_counts": dict(sorted(technique_counts.items())),
        "sha256": digest,
    }


def write_authchain_bundle(
    output_dir: Path,
    spec: AuthChainSpec | None = None,
) -> dict[str, object]:
    """Generate AuthChain, write CSV plus manifest, and return the manifest."""

    resolved = spec if spec is not None else AuthChainSpec()
    events = generate_authchain(resolved)
    csv_path = output_dir / "authchain.csv"
    digest = write_authchain(events, csv_path)
    manifest = build_manifest(resolved, events, digest)
    (output_dir / "authchain_manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    return manifest


def load_manifest(path: Path) -> dict[str, object]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"AuthChain manifest must be a mapping: {path}")
    return payload
