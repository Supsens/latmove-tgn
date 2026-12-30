"""Live controlled lateral-movement demo for the jury prototype."""

from __future__ import annotations

import threading
from dataclasses import asdict, dataclass, field

import numpy as np

from latmove_tgn.contracts import AuthEvent, EventBatch
from latmove_tgn.models.base import ModelBatch
from latmove_tgn.models.rarity import PairRarityScorer

WORKSTATIONS = tuple(f"WS-{index:02d}" for index in range(1, 13))
DOMAIN_CONTROLLER = "DC-01"
FILE_SERVER = "FILES-01"
MAIL = "MAIL-01"
JUMP = "JUMP-01"
ATTACK_SOURCE = "WS-07"
ALERT_THRESHOLD = 0.72
ATTACK_HOPS = (
    (ATTACK_SOURCE, JUMP, "RDP / NTLM", "RemoteInteractive"),
    (JUMP, DOMAIN_CONTROLLER, "Kerberos ticket", "Network"),
    (DOMAIN_CONTROLLER, FILE_SERVER, "SMB admin share", "Network"),
)


@dataclass(frozen=True, slots=True)
class DemoEvent:
    event_id: str
    timestamp: int
    source: str
    destination: str
    user: str
    technique: str
    logon_type: str
    is_attack: bool
    score: float
    is_alert: bool
    reasons: tuple[str, ...]

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass
class DemoState:
    clock: int = 0
    next_id: int = 1
    detected: bool = False
    detection_delay: int | None = None
    attack_started_at: int | None = None
    events: list[DemoEvent] = field(default_factory=list)
    pending_attack: list[tuple[str, str, str, str]] = field(default_factory=list)


class LiveDemoEngine:
    """Learn normal host pairs, then score a planted 3-hop lateral path."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._scorer = PairRarityScorer()
        self._state = DemoState()
        self.reset()

    def reset(self) -> dict[str, object]:
        with self._lock:
            self._scorer = PairRarityScorer()
            self._state = DemoState()
            for _ in range(240):
                self._observe_benign_silent()
            for _ in range(16):
                self._emit_benign_locked()
            return self._snapshot_locked()

    def tick(self) -> DemoEvent | None:
        with self._lock:
            if self._state.pending_attack:
                source, destination, technique, logon = self._state.pending_attack.pop(0)
                return self._emit_locked(
                    source,
                    destination,
                    user="ATTACKER@CORP",
                    technique=technique,
                    logon_type=logon,
                    is_attack=True,
                )
            return self._emit_benign_locked()

    def launch_attack(self) -> dict[str, object]:
        with self._lock:
            if not self._state.pending_attack:
                self._state.pending_attack = list(ATTACK_HOPS)
                self._state.attack_started_at = self._state.clock
                self._state.detected = False
                self._state.detection_delay = None
            return self._snapshot_locked()

    def snapshot(self) -> dict[str, object]:
        with self._lock:
            return self._snapshot_locked()

    def _usual_pairs(self) -> tuple[tuple[str, str], ...]:
        pairs = [(workstation, DOMAIN_CONTROLLER) for workstation in WORKSTATIONS]
        pairs.extend((workstation, MAIL) for workstation in WORKSTATIONS)
        pairs.append((DOMAIN_CONTROLLER, MAIL))
        return tuple(pairs)

    def _observe_benign_silent(self) -> None:
        pairs = self._usual_pairs()
        index = self._state.next_id % len(pairs)
        source, destination = pairs[index]
        batch = self._batch(source, destination, user="U01@CORP", label=0)
        self._scorer.observe(batch)
        self._state.next_id += 1
        self._state.clock += 3

    def _emit_benign_locked(self) -> DemoEvent:
        pairs = self._usual_pairs()
        index = self._state.next_id % len(pairs)
        source, destination = pairs[index]
        user_index = (self._state.next_id % 12) + 1
        return self._emit_locked(
            source,
            destination,
            user=f"U{user_index:02d}@CORP",
            technique="Kerberos",
            logon_type="Network",
            is_attack=False,
        )

    def _batch(self, source: str, destination: str, user: str, label: int) -> ModelBatch:
        auth = AuthEvent(
            event_id=self._state.next_id,
            timestamp=self._state.clock,
            source_user=user,
            source_host=source,
            destination_host=destination,
            authentication_type="Kerberos",
            logon_type="Network",
            success=True,
            label=label,
        )
        return ModelBatch(EventBatch((auth,)), np.zeros((1, 2), dtype=np.float64))

    def _emit_locked(
        self,
        source: str,
        destination: str,
        *,
        user: str,
        technique: str,
        logon_type: str,
        is_attack: bool,
    ) -> DemoEvent:
        event_id = f"demo-{self._state.next_id}"
        numeric_id = self._state.next_id
        self._state.next_id += 1
        self._state.clock += 8 if is_attack else 12
        auth = AuthEvent(
            event_id=numeric_id,
            timestamp=self._state.clock,
            source_user=user,
            source_host=source,
            destination_host=destination,
            authentication_type=technique,
            logon_type=logon_type,
            success=True,
            label=1 if is_attack else 0,
        )
        batch = ModelBatch(EventBatch((auth,)), np.zeros((1, 2), dtype=np.float64))
        prior = self._scorer.pair_counts[(source, destination)]
        score = float(self._scorer.score_before_observe(batch)[0])
        self._scorer.observe(batch)
        reasons: list[str] = []
        if prior == 0:
            reasons.append("New host pair never seen in normal traffic")
        if is_attack:
            reasons.append("Privilege destination on a rapid hop chain")
        if score >= ALERT_THRESHOLD:
            reasons.append(f"Pair-rarity score {score:.2f} ≥ {ALERT_THRESHOLD:.2f}")
        is_alert = score >= ALERT_THRESHOLD
        record = DemoEvent(
            event_id=event_id,
            timestamp=self._state.clock,
            source=source,
            destination=destination,
            user=user,
            technique=technique,
            logon_type=logon_type,
            is_attack=is_attack,
            score=score,
            is_alert=is_alert,
            reasons=tuple(reasons),
        )
        self._state.events.append(record)
        if is_attack and is_alert and not self._state.detected:
            self._state.detected = True
            started = self._state.attack_started_at or self._state.clock
            self._state.detection_delay = max(0, self._state.clock - started)
        return record

    def _snapshot_locked(self) -> dict[str, object]:
        events = self._state.events
        alerts = [event for event in events if event.is_alert]
        attack_events = [event for event in events if event.is_attack]
        tp = sum(1 for event in events if event.is_attack and event.is_alert)
        fp = sum(1 for event in events if (not event.is_attack) and event.is_alert)
        fn = sum(1 for event in events if event.is_attack and not event.is_alert)
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = (
            2 * precision * recall / (precision + recall) if precision + recall else 0.0
        )
        nodes: list[str] = []
        for event in attack_events:
            if event.source not in nodes:
                nodes.append(event.source)
            if event.destination not in nodes:
                nodes.append(event.destination)
        return {
            "detector": "pair_rarity",
            "detector_note": (
                "Same transparent host-pair rarity detector from the LANL comparison. "
                "It alerts when an authentication edge was never seen in normal traffic."
            ),
            "hosts": [DOMAIN_CONTROLLER, FILE_SERVER, MAIL, JUMP, *WORKSTATIONS],
            "threshold": ALERT_THRESHOLD,
            "detected": self._state.detected,
            "detection_delay_seconds": self._state.detection_delay,
            "attack_hops": [
                {
                    "source": source,
                    "destination": destination,
                    "technique": technique,
                }
                for source, destination, technique, _logon in ATTACK_HOPS
            ],
            "metrics": {
                "events": len(events),
                "alerts": len(alerts),
                "attack_events": len(attack_events),
                "tp": tp,
                "fp": fp,
                "fn": fn,
                "precision": precision,
                "recall": recall,
                "f1": f1,
            },
            "path": {
                "nodes": nodes,
                "edges": [event.as_dict() for event in attack_events],
            },
            "events": [event.as_dict() for event in events[-80:]],
        }


ENGINE = LiveDemoEngine()
