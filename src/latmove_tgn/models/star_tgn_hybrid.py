"""STAR-TGN Hybrid v3: frozen temporal/sequence experts and causal convex fusion.

Legacy STAR classes remain unchanged. Risk evidence never depends on this gate.
"""
from __future__ import annotations

import hashlib
import tempfile
from pathlib import Path

import numpy as np
import torch
from torch import nn

from latmove_tgn.models.base import ModelBatch
from latmove_tgn.models.gru import GRULinkScorer
from latmove_tgn.models.tgn_attn import TGAttentionScorer
from latmove_tgn.models.hybrid_state import (
    EmpiricalReference, HistoricalContext, SelectiveRiskState, canonical_batch,
)
from latmove_tgn.training.checkpoint import load_torch_checkpoint, save_torch_checkpoint
from latmove_tgn.training.cloud_guard import require_cloud


class STARTGNHybridScorer:
    model_name = 'star_tgn_hybrid'
    version = 'star-hybrid-v3.0'
    input_dim = 11  # two scores, six history features, two risks, flow coverage

    def __init__(self, seed, hidden_dim=32, epochs=20, learning_rate=.001,
                 neighbor_limit=10, device='cpu', fusion='learned', use_risk=True,
                 use_path_context=True, use_sequence=True, flow_coverage_index=None,
                 risk_decay_seconds=1800., risk_propagate=.8):
        if fusion not in ('learned', 'average'):
            raise ValueError('fusion must be learned or average')
        if hidden_dim <= 0 or epochs <= 0 or learning_rate <= 0:
            raise ValueError('dimensions, epochs and learning rate must be positive')
        self.seed = seed; self.hidden_dim = hidden_dim; self.epochs = epochs
        self.learning_rate = learning_rate; self.neighbor_limit = neighbor_limit
        self.device = torch.device(device); self.fusion = fusion
        self.use_risk = use_risk; self.use_path_context = use_path_context
        self.use_sequence = use_sequence; self.flow_coverage_index = flow_coverage_index
        self.risk_decay_seconds = risk_decay_seconds; self.risk_propagate = risk_propagate
        self.graph = None; self.sequence = None
        torch.manual_seed(seed)
        self.head = nn.Sequential(nn.Linear(self.input_dim, hidden_dim), nn.Tanh(),
                                  nn.Linear(hidden_dim, 1)).to(self.device)
        # Start at the exact mean control; training must earn any departure.
        nn.init.zeros_(self.head[-1].weight); nn.init.zeros_(self.head[-1].bias)
        self.risk = SelectiveRiskState(decay_seconds=risk_decay_seconds, propagation=risk_propagate)
        self.context = HistoricalContext()
        self.last_timestamp = None
        self.training_losses = []
        self.expert_identities = {}

    def bind_experts(self, graph, sequence, graph_reference, sequence_reference):
        self.graph, self.sequence = graph, sequence
        for expert in (graph, sequence):
            expert.network.eval()
            for parameter in expert.network.parameters():
                parameter.requires_grad_(False); parameter.grad = None
        self.risk.graph_reference = EmpiricalReference.from_scores(graph_reference)
        self.risk.sequence_reference = EmpiricalReference.from_scores(sequence_reference)
        self.expert_identities = {name: network_fingerprint(expert.network)
                                 for name, expert in [('graph', graph), ('sequence', sequence)]}
        self.reset_state()

    def _check(self, batch):
        if self.graph is None or self.sequence is None:
            raise RuntimeError('hybrid experts must be fitted or loaded before scoring')
        if self.last_timestamp is not None and batch.timestamp <= self.last_timestamp:
            raise ValueError('score and commit each complete timestamp once in increasing order')

    def expert_scores(self, batch):
        self._check(batch)
        ordered, inverse = canonical_batch(batch)
        graph = self.graph.score_before_observe(ordered)[inverse]
        sequence = self.sequence.score_before_observe(ordered)[inverse] if self.use_sequence else graph.copy()
        return graph, sequence

    def fusion_inputs(self, batch):
        graph, sequence = self.expert_scores(batch)
        context = self.context.features(batch, self.risk)
        if not self.use_path_context: context.fill(0)
        if not self.use_risk or not self.use_sequence: context[:, 5] = 0
        risks = np.array([[self.risk.value(e.source_host, batch.timestamp),
                           self.risk.value(e.destination_host, batch.timestamp)]
                          for e in batch.events.events], dtype=np.float32)
        if not self.use_risk or not self.use_sequence: risks.fill(0)
        coverage = np.zeros((len(graph), 1), dtype=np.float32)
        if self.flow_coverage_index is not None:
            coverage[:,0] = batch.features[:,self.flow_coverage_index]
        if not self.use_sequence: sequence = graph.copy()
        return np.column_stack((graph, sequence, context, risks, coverage)).astype(np.float32)

    def fuse_tensor(self, inputs):
        inputs = inputs.to(device=self.device, dtype=torch.float32)
        if not self.use_sequence:
            gate = torch.ones(len(inputs), device=self.device)
        elif self.fusion == 'average':
            gate = torch.full((len(inputs),), .5, device=self.device)
        else:
            gate = torch.sigmoid(self.head(inputs).squeeze(1))
        return gate * inputs[:,0] + (1-gate) * inputs[:,1], gate

    def component_scores(self, batch):
        inputs = self.fusion_inputs(batch)
        with torch.no_grad():
            score, gate = self.fuse_tensor(torch.as_tensor(inputs))
        return {'graph_score': inputs[:,0].astype(float),
                'sequence_score': inputs[:,1].astype(float),
                'gate': gate.cpu().numpy().astype(float),
                'anomaly_score': score.cpu().numpy().astype(float),
                'source_risk': inputs[:,8].astype(float),
                'destination_risk': inputs[:,9].astype(float),
                'risk_evidence': self.risk.evidence(inputs[:,0], inputs[:,1]) if self.use_risk and self.use_sequence else np.zeros(len(inputs)),
                'flow_coverage': inputs[:,10].astype(float)}

    def score_before_observe(self, batch):
        return self.component_scores(batch)['anomaly_score']

    def observe(self, batch):
        self._check(batch)
        batch, _ = canonical_batch(batch)
        graph, sequence = self.expert_scores(batch)
        evidence = self.risk.evidence(graph, sequence) if self.use_risk and self.use_sequence else np.zeros(len(graph))
        self.risk.commit(batch.timestamp,
                         [(e.source_host,e.destination_host) for e in batch.events.events], evidence)
        self.graph.observe(batch)
        if self.use_sequence:self.sequence.observe(batch)
        self.context.observe(batch)
        self.last_timestamp = batch.timestamp

    def reset_state(self):
        for expert in (self.graph, self.sequence):
            if expert is not None: expert.reset_state()
        self.risk.reset(); self.context = HistoricalContext(); self.last_timestamp = None

    def fit(self, batches):
        require_cloud()
        self.fit_with_validation(batches, ())

    def fit_with_validation(self, batches, validation, work_dir=None, patience=3):
        require_cloud()
        from latmove_tgn.training.hybrid_trainer import fit_hybrid
        fit_hybrid(self, batches, validation, work_dir, patience)

    def configuration(self):
        return {key:getattr(self,key) for key in ('seed','hidden_dim','epochs','learning_rate',
                'neighbor_limit','fusion','use_risk','use_path_context','use_sequence',
                'flow_coverage_index','risk_decay_seconds','risk_propagate')}

    def save(self, path):
        if self.graph is None or self.sequence is None: raise RuntimeError('no fitted experts')
        with tempfile.TemporaryDirectory() as temp:
            g = Path(temp)/'graph.pt'; s = Path(temp)/'sequence.pt'
            self.graph.save(g); self.sequence.save(s)
            payload = {'kind':self.model_name,'version':self.version,'config':self.configuration(),
                       'graph':load_torch_checkpoint(g),'sequence':load_torch_checkpoint(s),
                       'head':self.head.state_dict(),'risk':self.risk.state_dict(),
                       'context':self.context.state_dict(),'last_timestamp':self.last_timestamp,
                       'training_losses':self.training_losses,'expert_identities':self.expert_identities}
            save_torch_checkpoint(Path(path),payload)

    @classmethod
    def load(cls, path, device='cpu'):
        payload = load_torch_checkpoint(Path(path))
        if payload.get('kind') != cls.model_name or payload.get('version') != cls.version:
            raise ValueError('incompatible hybrid checkpoint')
        obj = cls(**payload['config'],device=device)
        with tempfile.TemporaryDirectory() as temp:
            g = Path(temp)/'graph.pt'; s = Path(temp)/'sequence.pt'
            save_torch_checkpoint(g,payload['graph']); save_torch_checkpoint(s,payload['sequence'])
            obj.graph = TGAttentionScorer.load(g); obj.sequence = GRULinkScorer.load(s)
        for expert in (obj.graph,obj.sequence):
            move_expert(expert,obj.device)
            for parameter in expert.network.parameters(): parameter.requires_grad_(False)
        obj.head.load_state_dict(payload['head']); obj.head.eval()
        obj.risk = SelectiveRiskState.from_state_dict(payload['risk'])
        obj.context = HistoricalContext.from_state_dict(payload['context'])
        obj.last_timestamp = payload['last_timestamp']; obj.training_losses = payload['training_losses']
        obj.expert_identities = payload['expert_identities']
        return obj

    def parameter_fingerprint(self):
        return ':'.join(network_fingerprint(x) for x in (self.graph.network,self.sequence.network,self.head))


def network_fingerprint(network):
    digest = hashlib.sha256()
    for name,tensor in sorted(network.state_dict().items()):
        digest.update(name.encode()); digest.update(tensor.detach().cpu().numpy().tobytes())
    return digest.hexdigest()


def move_expert(expert, device):
    expert.device = torch.device(device); expert.network.to(device)
    for attr in ('memory','online_state'):
        if hasattr(expert,attr):
            setattr(expert,attr,{k:v.to(device) for k,v in getattr(expert,attr).items()})
