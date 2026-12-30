"""Versioned LANL enriched protocol. Historical preprocessing stays untouched."""
from __future__ import annotations
import hashlib
import heapq
from dataclasses import dataclass


@dataclass(frozen=True)
class ProtocolV3:
    name: str='lanl-enriched-v3-20261106'
    train_end: int=14*86400
    validation_end: int=21*86400
    end_time: int=30*86400
    train_benign_cap: int=100000
    validation_benign_cap: int=100000
    test_benign_cap: int=250000
    minimum_positives: int=20
    sample_seed: int=20261106
    previously_examined: bool=True

    def partition(self,timestamp):
        if timestamp<0: raise ValueError('negative time')
        if timestamp<self.train_end: return 'train'
        if timestamp<self.validation_end: return 'validation'
        if timestamp<self.end_time: return 'test'
        return None


def sample_rank(event,seed):
    text=f'{seed}|{event.event_id}|{event.timestamp}|{event.source_host}|{event.destination_host}'
    return int.from_bytes(hashlib.blake2b(text.encode(),digest_size=8).digest(),'big')


class PartitionSampler:
    """Keep all positives and the smallest seeded hashes over the whole window."""
    def __init__(self,benign_cap,seed):
        if benign_cap<1: raise ValueError('benign cap must be positive')
        self.cap=benign_cap; self.seed=seed; self.heap=[]; self.positives=[]
        self.seen=0

    def add(self,event):
        self.seen+=1
        if event.label:
            self.positives.append(event); return
        rank=sample_rank(event,self.seed); entry=(-rank,-event.event_id,event)
        if len(self.heap)<self.cap: heapq.heappush(self.heap,entry)
        elif entry[:2]>self.heap[0][:2]: heapq.heapreplace(self.heap,entry)

    def selected(self):
        return tuple(sorted(self.positives+[x[2] for x in self.heap],key=lambda e:(e.timestamp,e.event_id)))


def select_partition(events,benign_cap,seed):
    sampler=PartitionSampler(benign_cap,seed)
    for event in events: sampler.add(event)
    return sampler.selected()


def audit_coverage(positive_counts,protocol):
    failed={name:positive_counts.get(name,0) for name in ('validation','test')
            if positive_counts.get(name,0)<protocol.minimum_positives}
    if failed:
        raise ValueError(f'positive coverage failed: {failed}; revise and version the protocol before tuning')
