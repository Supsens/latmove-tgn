"""Completed-flow histories. Totals are unavailable until end time < auth time."""
from __future__ import annotations
from collections import defaultdict, deque
from dataclasses import dataclass
import numpy as np

WINDOWS=(60,300,1800)
FLOW_FEATURE_NAMES=('flow_source_available',)+tuple(
    f'flow_{name}_{window}s' for window in WINDOWS
    for name in ('count','packets','bytes','duration','tcp_fraction','udp_fraction','matched'))


@dataclass(frozen=True,slots=True)
class FlowRecord:
    start: int
    duration: int
    source: str
    destination: str
    protocol: int
    packets: int
    bytes: int

    def __post_init__(self):
        if min(self.start,self.duration,self.packets,self.bytes)<0:
            raise ValueError('flow times and totals must be nonnegative')

    @property
    def end(self): return self.start+self.duration


class CompletedFlowContext:
    """Consume a completion-sorted stream; purge stale flows globally."""
    def __init__(self, flows, available=True):
        self.available=bool(available)
        self.iterator=iter(flows); self.pending=next(self.iterator,None)
        self.by_pair=defaultdict(deque); self.expiry=deque()
        self.last_timestamp=None; self.last_end=-1

    def _advance(self,timestamp):
        if self.last_timestamp is not None and timestamp<self.last_timestamp:
            raise ValueError('authentication queries must be chronological')
        cutoff=timestamp-max(WINDOWS)
        while self.pending is not None and self.pending.end<timestamp:
            flow=self.pending
            if flow.end<self.last_end: raise ValueError('flows must be sorted by completion time')
            self.last_end=flow.end
            if flow.end>=cutoff:
                key=(flow.source,flow.destination)
                self.by_pair[key].append(flow); self.expiry.append((flow.end,key))
            self.pending=next(self.iterator,None)
        while self.expiry and self.expiry[0][0]<cutoff:
            _,key=self.expiry.popleft(); self.by_pair[key].popleft()
            if not self.by_pair[key]: del self.by_pair[key]
        self.last_timestamp=timestamp

    def features(self,source,destination,timestamp):
        self._advance(timestamp)
        rows=self.by_pair.get((source,destination),())
        result=[float(self.available)]
        for window in WINDOWS:
            subset=[flow for flow in rows if timestamp-window<=flow.end<timestamp]
            n=len(subset)
            result.extend([n,sum(f.packets for f in subset),sum(f.bytes for f in subset),
                           sum(f.duration for f in subset),
                           sum(f.protocol==6 for f in subset)/max(n,1),
                           sum(f.protocol==17 for f in subset)/max(n,1),float(n>0)])
        return np.asarray(result,dtype=np.float64)
