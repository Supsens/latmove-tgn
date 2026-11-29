"""Protocol adapter around pinned, unmodified twitter-research/TGN sources.

The full host roster allocates zero-feature memory slots only. Neighborhood
queries in the reference implementation require time < query time. Labels are
never passed to its network. All equal-time events are canonicalized together.
"""
import sys
from pathlib import Path

import numpy as np
import torch

from latmove_tgn.models.hybrid_state import canonical_batch
from latmove_tgn.training.checkpoint import load_torch_checkpoint,save_torch_checkpoint

REFERENCE_COMMIT='d55bbe678acabb9fc3879c408fd1f2e15919667c'


class OfficialTGNScorer:
    model_name='official_tgn'

    def __init__(self,seed,hidden_dim=32,epochs=20,learning_rate=.001,device='cpu',neighbor_limit=10):
        self.seed=seed;self.hidden_dim=hidden_dim;self.epochs=epochs;self.learning_rate=learning_rate
        self.device=torch.device(device);self.neighbor_limit=neighbor_limit
        self.network=None;self.training_losses=[];self.last_timestamp=None
        self.node_to_index={};self.event_to_edge={};self.records=[];self.edge_features=None

    def prepare(self,batches):
        batches=tuple(canonical_batch(b)[0] for b in batches)
        nodes=sorted({h for b in batches for e in b.events.events for h in (e.source_host,e.destination_host)})
        self.node_to_index={n:i for i,n in enumerate(nodes,1)}
        self.records=[];features=[np.zeros(batches[0].features.shape[1],dtype=np.float32)]
        for b in batches:
            for i,e in enumerate(b.events.events):
                edge=len(features);self.event_to_edge[e.event_id]=edge
                self.records.append((self.node_to_index[e.source_host],self.node_to_index[e.destination_host],edge,e.timestamp))
                features.append(b.features[i])
        self.edge_features=torch.as_tensor(np.asarray(features,dtype=np.float32))
        self._build_network()

    def _build_network(self):
        root=Path(__file__).resolve().parents[3]/'third_party'/'tgn'
        if not root.is_dir():raise RuntimeError('pinned official TGN source missing')
        if str(root) not in sys.path:sys.path.insert(0,str(root))
        from model.tgn import TGN
        from utils.utils import NeighborFinder
        adjacency=[[] for _ in range(len(self.node_to_index)+1)]
        for source,destination,edge,timestamp in self.records:
            adjacency[source].append((destination,edge,timestamp));adjacency[destination].append((source,edge,timestamp))
        torch.manual_seed(self.seed)
        self.network=TGN(NeighborFinder(adjacency,uniform=False),
            np.zeros((len(adjacency),self.hidden_dim),dtype=np.float32),self.edge_features.numpy(),self.device,
            n_layers=1,n_heads=2,dropout=0.,use_memory=True,memory_update_at_start=True,
            message_dimension=self.hidden_dim,memory_dimension=self.hidden_dim,n_neighbors=self.neighbor_limit,
            aggregator_type='mean',memory_updater_type='gru').to(self.device)
        from latmove_tgn.models.reference_memory_commit import attach_projected_memory_commit
        attach_projected_memory_commit(self.network)
        self.reset_state()

    def _arguments(self,batch,negatives=None):
        ordered,_=canonical_batch(batch)
        events=ordered.events.events
        if self.last_timestamp is not None and batch.timestamp<=self.last_timestamp:raise ValueError('reference replay must advance timestamp atomically')
        src=np.array([self.node_to_index[e.source_host] for e in events],dtype=np.int64)
        dst=np.array([self.node_to_index[e.destination_host] for e in events],dtype=np.int64)
        negative=dst if negatives is None else np.array([self.node_to_index[n] for n in negatives],dtype=np.int64)
        return src,dst,negative,np.full(len(events),batch.timestamp,dtype=np.float64),np.array([self.event_to_edge[e.event_id] for e in events]),self.neighbor_limit

    def train_probabilities(self,batch,negatives):
        self.network.train()
        positive,negative=self.network.compute_edge_probabilities(*self._arguments(batch,negatives))
        self.last_timestamp=batch.timestamp
        return positive.reshape(-1),negative.reshape(-1)

    def score_before_observe(self,batch):
        _,inverse=canonical_batch(batch)
        self.network.eval();backup=self.network.memory.backup_memory()
        with torch.no_grad():positive,_=self.network.compute_edge_probabilities(*self._arguments(batch))
        self.network.memory.restore_memory(backup)
        return (1-positive.reshape(-1).cpu().numpy()).astype(np.float64)[inverse]

    def observe(self,batch):
        self.network.eval()
        with torch.no_grad():self.network.compute_edge_probabilities(*self._arguments(batch))
        self.network.memory.detach_memory();self.last_timestamp=batch.timestamp

    def reset_state(self):
        if self.network is not None:self.network.memory.__init_memory__()
        self.last_timestamp=None

    def fit(self,batches):
        from latmove_tgn.training.official_trainer_v3 import train_official_reference
        if self.network is None:self.prepare(batches)
        return train_official_reference(self,batches,(),None)

    def save(self,path):
        memory=self.network.memory.backup_memory()
        safe_memory=(memory[0],memory[1],{int(k):v for k,v in memory[2].items()})
        save_torch_checkpoint(Path(path),{'kind':self.model_name,'commit':REFERENCE_COMMIT,
            'configuration':{k:getattr(self,k) for k in ('seed','hidden_dim','epochs','learning_rate','neighbor_limit')},
            'nodes':self.node_to_index,'events':self.event_to_edge,'records':self.records,'edge_features':self.edge_features,
            'network':self.network.state_dict(),'memory':safe_memory,'last_timestamp':self.last_timestamp,'losses':self.training_losses})

    @classmethod
    def load(cls,path):
        payload=load_torch_checkpoint(Path(path))
        if payload['commit']!=REFERENCE_COMMIT:raise ValueError('reference commit mismatch')
        model=cls(**payload['configuration']);model.node_to_index=payload['nodes'];model.event_to_edge=payload['events']
        model.records=payload['records'];model.edge_features=payload['edge_features'];model._build_network()
        model.network.load_state_dict(payload['network']);model.network.memory.restore_memory(payload['memory'])
        model.last_timestamp=payload['last_timestamp'];model.training_losses=payload['losses']
        return model
