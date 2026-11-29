"""Label-free, gradient-free state for the versioned STAR hybrid."""
from __future__ import annotations

from collections import Counter, defaultdict, deque
from dataclasses import dataclass
from math import exp, log1p

import numpy as np

from latmove_tgn.models.base import ModelBatch


@dataclass(frozen=True)
class EmpiricalReference:
    """Frozen training distribution; midranks make ties non-extreme."""
    values: np.ndarray

    @classmethod
    def from_scores(cls, scores):
        values = np.asarray(scores, dtype=np.float64).reshape(-1)
        if not len(values) or not np.isfinite(values).all():
            raise ValueError('reference scores must be finite and non-empty')
        values = np.sort(values.copy())
        values.flags.writeable = False
        return cls(values)

    def percentiles(self, scores):
        scores = np.asarray(scores, dtype=np.float64)
        if not np.isfinite(scores).all():
            raise ValueError('scores must be finite')
        left = np.searchsorted(self.values, scores, side='left')
        right = np.searchsorted(self.values, scores, side='right')
        return (left + right) / (2.0 * len(self.values))


class SelectiveRiskState:
    def __init__(self, graph_reference=None, sequence_reference=None,
                 decay_seconds=1800.0, propagation=0.8):
        if decay_seconds <= 0 or not 0 <= propagation <= 1:
            raise ValueError('invalid risk configuration')
        self.graph_reference = graph_reference
        self.sequence_reference = sequence_reference
        self.decay_seconds = float(decay_seconds)
        self.propagation = float(propagation)
        self.hosts: dict[str, tuple[float, int]] = {}
        self.last_timestamp = None

    def evidence(self, graph, sequence):
        if self.graph_reference is None or self.sequence_reference is None:
            raise RuntimeError('risk references must be fitted on training scores')
        joint = np.minimum(self.graph_reference.percentiles(graph),
                           self.sequence_reference.percentiles(sequence))
        return np.clip((joint - .95) / .05, 0., 1.)

    def value(self, host, timestamp):
        value, previous = self.hosts.get(host, (0., timestamp))
        if timestamp < previous:
            raise ValueError('cannot read risk before its update')
        return value * exp(-(timestamp - previous) / self.decay_seconds)

    def commit(self, timestamp, edges, evidence):
        if self.last_timestamp is not None and timestamp <= self.last_timestamp:
            raise ValueError('commit each complete timestamp exactly once in order')
        evidence = np.asarray(evidence, dtype=float)
        if evidence.shape != (len(edges),) or not np.isfinite(evidence).all():
            raise ValueError('one finite evidence value per edge is required')
        if ((evidence < 0) | (evidence > 1)).any():
            raise ValueError('risk evidence must be in [0, 1]')
        pending = {}
        for (source, destination), seed in zip(edges, evidence, strict=True):
            candidate = max(self.value(destination, timestamp), float(seed),
                            self.propagation * self.value(source, timestamp)
                            * min(1., float(seed) / .25))
            pending[destination] = max(pending.get(destination, 0.), candidate)
        self.hosts.update({host: (value, timestamp) for host, value in pending.items()})
        self.last_timestamp = timestamp

    def reset(self):
        self.hosts.clear()
        self.last_timestamp = None

    def snapshot(self):
        return self.last_timestamp, tuple(sorted(self.hosts.items()))

    def state_dict(self):
        return {'hosts': dict(self.hosts), 'last_timestamp': self.last_timestamp,
                'decay_seconds': self.decay_seconds, 'propagation': self.propagation,
                'graph_reference': None if self.graph_reference is None else self.graph_reference.values.tolist(),
                'sequence_reference': None if self.sequence_reference is None else self.sequence_reference.values.tolist()}

    @classmethod
    def from_state_dict(cls, state):
        refs = [None if state[k] is None else EmpiricalReference.from_scores(state[k])
                for k in ('graph_reference', 'sequence_reference')]
        result = cls(*refs, decay_seconds=state['decay_seconds'], propagation=state['propagation'])
        result.hosts = {k: tuple(v) for k, v in state['hosts'].items()}
        result.last_timestamp = state['last_timestamp']
        return result


def canonical_batch(batch: ModelBatch):
    """Stable tie order prevents neighbor truncation depending on input row order."""
    order = np.array(sorted(range(len(batch.events.events)), key=lambda i: (
        batch.events.events[i].event_id, batch.events.events[i].source_host,
        batch.events.events[i].destination_host)), dtype=int)
    from latmove_tgn.contracts import EventBatch
    return ModelBatch(EventBatch(tuple(batch.events.events[i] for i in order)),
                      batch.features[order]), np.argsort(order)


class HistoricalContext:
    """Directed past-neighbor paths and host roles, independent of attack labels."""
    def __init__(self, window=1800, neighbor_limit=32):
        self.window = window
        self.neighbor_limit = neighbor_limit
        self.outgoing = defaultdict(deque)
        self.incoming = defaultdict(deque)
        self.out_count = Counter()
        self.in_count = Counter()
        self.pair_count = Counter()

    def features(self, batch, risk):
        result = []
        for e in batch.events.events:
            cutoff = e.timestamp - self.window
            outgoing = {v for t, v in self.outgoing.get(e.source_host, ()) if t >= cutoff}
            incoming = {u for t, u in self.incoming.get(e.destination_host, ()) if t >= cutoff}
            predecessors = {u for t, u in self.incoming.get(e.source_host, ()) if t >= cutoff}
            result.append([
                log1p(self.out_count[e.source_host]) / 10,
                log1p(self.in_count[e.destination_host]) / 10,
                log1p(self.pair_count[(e.source_host, e.destination_host)]) / 10,
                len(outgoing & incoming) / self.neighbor_limit,
                len(predecessors) / self.neighbor_limit,
                max((risk.value(u, e.timestamp) for u in predecessors), default=0.),
            ])
        return np.asarray(result, dtype=np.float32)

    def observe(self, batch):
        batch, _ = canonical_batch(batch)
        for e in batch.events.events:
            self.out_count[e.source_host] += 1
            self.in_count[e.destination_host] += 1
            self.pair_count[(e.source_host, e.destination_host)] += 1
            for mapping, host, other in [(self.outgoing, e.source_host, e.destination_host),
                                         (self.incoming, e.destination_host, e.source_host)]:
                history = mapping[host]
                history.append((e.timestamp, other))
                while history and (len(history) > self.neighbor_limit or history[0][0] < e.timestamp-self.window):
                    history.popleft()

    def state_dict(self):
        return {'window': self.window, 'neighbor_limit': self.neighbor_limit,
                'outgoing': {k: list(v) for k, v in self.outgoing.items()},
                'incoming': {k: list(v) for k, v in self.incoming.items()},
                'out_count': dict(self.out_count), 'in_count': dict(self.in_count),
                'pairs': [(u, v, n) for (u, v), n in self.pair_count.items()]}

    @classmethod
    def from_state_dict(cls, state):
        obj = cls(state['window'], state['neighbor_limit'])
        for name in ('outgoing', 'incoming'):
            setattr(obj, name, defaultdict(deque, {k: deque(v) for k, v in state[name].items()}))
        obj.out_count.update(state['out_count']); obj.in_count.update(state['in_count'])
        obj.pair_count.update({(u,v):n for u,v,n in state['pairs']})
        return obj
