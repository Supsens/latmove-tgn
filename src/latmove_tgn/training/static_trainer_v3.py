"""Seeded, validation-selected and resumable static GraphSAGE control."""
import hashlib
import json
import os
import time
from pathlib import Path

import numpy as np
import torch
from torch.nn import functional as F

from latmove_tgn.models.graphsage import GraphSAGELinkScorer, _GraphSAGENetwork, _static_negative_pairs
from latmove_tgn.training.checkpoint import load_torch_checkpoint, save_torch_checkpoint
from latmove_tgn.training.cloud_guard import require_cloud
from latmove_tgn.training.hybrid_trainer import TrainingInterrupted, clean_batches, model_payload, restore_payload, training_signature, validation_ap


class StaticGraphSAGEV3Scorer(GraphSAGELinkScorer):
    """Same static graph baseline with one embedding computation per replay."""
    def reset_state(self):
        self._replay_embeddings=None

    def score_many(self,batches):
        network=self._require_network();network.eval()
        with torch.no_grad():
            embeddings=getattr(self,'_replay_embeddings',None)
            if embeddings is None:
                embeddings=network(self.edge_index);self._replay_embeddings=embeddings
            events=[e for b in batches for e in b.events.events]
            source=torch.tensor([self._index(e.source_host) for e in events],device=self.device)
            dest=torch.tensor([self._index(e.destination_host) for e in events],device=self.device)
            scores=1-torch.sigmoid(self._link_logits(embeddings,source,dest))
        return scores.cpu().numpy().astype(np.float64)

    def score_before_observe(self,batch):
        return self.score_many((batch,))


def train_static_graph(scorer,batches,validation,work_dir,patience=3):
    require_cloud();train=clean_batches(batches)
    signature=hashlib.sha256((training_signature(train,scorer)+training_signature(validation,scorer)
        +str([e.label for b in validation for e in b.events.events])+str(patience)).encode()).hexdigest()
    work=Path(work_dir);work.mkdir(parents=True,exist_ok=True);checkpoint=work/'training.pt'
    torch.manual_seed(scorer.seed)
    nodes=sorted({h for b in train for e in b.events.events for h in (e.source_host,e.destination_host)})
    scorer.node_to_index={n:i for i,n in enumerate(nodes,1)}
    edges=[(scorer._index(e.source_host),scorer._index(e.destination_host)) for b in train for e in b.events.events]
    scorer.edge_index=torch.tensor(edges+[(v,u) for u,v in edges],dtype=torch.long,device=scorer.device).T.contiguous()
    scorer.network=_GraphSAGENetwork(len(nodes)+1,scorer.hidden_dim).to(scorer.device)
    negatives=_static_negative_pairs(edges,list(scorer.node_to_index.values()))
    positive=torch.tensor(edges,dtype=torch.long,device=scorer.device).T
    negative=torch.tensor(negatives,dtype=torch.long,device=scorer.device).T if negatives else None
    optimizer=torch.optim.Adam(scorer.network.parameters(),lr=scorer.learning_rate)
    state={'epoch':0,'best':-float('inf'),'wait':0,'best_state':None,'completed':False}
    if checkpoint.exists():
        payload=load_torch_checkpoint(checkpoint)
        if payload['signature']!=signature:raise ValueError('static resume input/configuration mismatch')
        restore_payload(scorer,payload['model']);state=payload['state']
        if state['completed']:return scorer
        optimizer=torch.optim.Adam(scorer.network.parameters(),lr=scorer.learning_rate)
        optimizer.load_state_dict(payload['optimizer'])
    while state['epoch']<scorer.epochs:
        scorer.network.train();optimizer.zero_grad()
        embeddings=scorer.network(scorer.edge_index)
        logits=scorer._link_logits(embeddings,positive[0],positive[1])
        loss=F.binary_cross_entropy_with_logits(logits,torch.ones_like(logits))
        if negative is not None:
            logits=scorer._link_logits(embeddings,negative[0],negative[1])
            loss=loss+F.binary_cross_entropy_with_logits(logits,torch.zeros_like(logits))
        loss.backward();torch.nn.utils.clip_grad_norm_(scorer.network.parameters(),1.,error_if_nonfinite=True)
        optimizer.step();scorer.training_losses.append(float(loss.detach()))
        metric=validation_ap(scorer,train,validation)
        if metric>state['best']:
            state['best']=metric;state['wait']=0
            state['best_state']={k:v.detach().cpu().clone() for k,v in scorer.network.state_dict().items()}
        else:state['wait']+=1
        state['epoch']+=1
        state['completed']=state['epoch']>=scorer.epochs or state['wait']>=patience
        if state['completed']:scorer.network.load_state_dict(state['best_state'])
        scorer.reset_state()
        save_torch_checkpoint(checkpoint,{'signature':signature,'state':state,'model':model_payload(scorer),'optimizer':optimizer.state_dict()})
        print(json.dumps({'model':'graphsage','epoch':state['epoch'],'selection_metric':metric}),flush=True)
        if time.time()>float(os.environ.get('STAR_TGN_DEADLINE','inf')):raise TrainingInterrupted('static epoch checkpoint saved')
        if state['completed']:break
    scorer.network.eval();scorer.reset_state();scorer.save(work/'expert.pt')
    return scorer
