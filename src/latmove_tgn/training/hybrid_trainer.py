"""Cloud-only, checkpointed optimization for the v3 temporal experiments.

Training objectives never read attack labels. Validation labels select checkpoints
only; all observed training attacks remain in the self-supervised stream.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import tempfile
import time
from dataclasses import replace
from pathlib import Path

import numpy as np
import torch
from sklearn.metrics import average_precision_score
from torch.nn import functional as F

from latmove_tgn.contracts import EventBatch
from latmove_tgn.models.base import ModelBatch, replay_batches
from latmove_tgn.models.gru import GRULinkScorer
from latmove_tgn.models.tgn_attn import TGAttentionScorer
from latmove_tgn.models.hybrid_state import canonical_batch
from latmove_tgn.models.star_tgn_hybrid import move_expert
from latmove_tgn.training.checkpoint import load_torch_checkpoint, save_torch_checkpoint
from latmove_tgn.training.cloud_guard import require_cloud
from latmove_tgn.training.negative_sampling import TemporalNegativeSampler
from latmove_tgn.training.hard_negative_sampling import PlausibleNegativeSampler


class TrainingInterrupted(RuntimeError):
    pass


class FastTemporalSampler(TemporalNegativeSampler):
    """Uniform rejection sampling avoids sorting all hosts for every event."""
    def __init__(self,seed):
        super().__init__(seed); self.pool=[]

    def sample(self,source,true_destination,count):
        if len(self.pool)!=len(self.seen_nodes): self.pool=sorted(self.seen_nodes)
        if not self.pool: raise ValueError('no visible nodes')
        result=[]
        for _ in range(count):
            for _attempt in range(32):
                node=self.pool[int(torch.randint(len(self.pool),(1,),generator=self.generator)[0])]
                if node not in (source,true_destination) and (source,node) not in self.seen_edges:
                    result.append(node); break
            else: result.extend(super().sample(source,true_destination,1))
        return tuple(result)


def training_signature(batches, scorer):
    h = hashlib.sha256()
    h.update(json.dumps({k:getattr(scorer,k,None) for k in
        ('model_name','seed','hidden_dim','learning_rate','epochs','neighbor_limit','negative_count',
         'use_memory','use_time','use_edge_features','use_risk_gate','use_grl','grl_weight',
         'hard_negative_rate','technique_mask_rate')},sort_keys=True).encode())
    for batch in batches:
        batch,_ = canonical_batch(batch)
        h.update(batch.features.tobytes())
        for e in batch.events.events:
            h.update(f'{e.event_id}|{e.timestamp}|{e.source_host}|{e.destination_host}\n'.encode())
    return h.hexdigest()


def clean_batches(batches):
    return tuple(canonical_batch(ModelBatch(EventBatch(tuple(replace(e,label=0)
        for e in b.events.events)),b.features))[0] for b in batches)


def model_payload(scorer):
    with tempfile.TemporaryDirectory() as temp:
        path=Path(temp)/'model.pt'; scorer.save(path)
        return load_torch_checkpoint(path)


def restore_payload(scorer, payload):
    device=scorer.device
    with tempfile.TemporaryDirectory() as temp:
        path=Path(temp)/'model.pt'; save_torch_checkpoint(path,payload)
        loaded=type(scorer).load(path)
    scorer.__dict__.update(loaded.__dict__)
    move_expert(scorer,device)


def negative_batch(batch, sampler):
    rows=[]; events=[]
    # Exclude every observed edge at this timestamp from corruptions as well as
    # historical positives, without exposing current edges to the sampler state.
    current={(e.source_host,e.destination_host) for e in batch.events.events}
    for i,e in enumerate(batch.events.events):
        try: destination=sampler.sample(e.source_host,e.destination_host,1)[0]
        except ValueError: continue
        if (e.source_host,destination) in current: continue
        rows.append(i); events.append(replace(e,destination_host=destination,label=0))
    return None if not rows else ModelBatch(EventBatch(tuple(events)),batch.features[rows])


def validation_ap(scorer, train, validation):
    scorer.reset_state()
    for batch in train: scorer.observe(batch)
    scores=scorer.score_many(clean_batches(validation)) if hasattr(scorer,'score_many') else replay_batches(scorer,clean_batches(validation))
    labels=np.array([e.label for b in validation for e in canonical_batch(b)[0].events.events])
    if not len(labels) or len(np.unique(labels))<2:
        raise ValueError('AP selection requires positive and negative validation events')
    return float(average_precision_score(labels,scores))


def train_temporal_expert(scorer, batches, validation=(), work_dir=None, patience=3,
                          checkpoint_every=64, interrupt_after_steps=None):
    require_cloud()
    train=clean_batches(batches)
    if not train: raise ValueError('empty training stream')
    signature=hashlib.sha256((training_signature(train,scorer)+training_signature(validation,scorer)
        +str([e.label for b in validation for e in b.events.events])+str(patience)).encode()).hexdigest()
    work=Path(work_dir) if work_dir else Path(tempfile.mkdtemp(prefix='star-expert-'))
    work.mkdir(parents=True,exist_ok=True); checkpoint=work/'training.pt'
    scorer._build(train)
    optimizer=torch.optim.Adam(scorer.network.parameters(),lr=scorer.learning_rate)
    state={'epoch':0,'next_batch':0,'steps':0,'loss_sum':0.,'loss_count':0,
           'best_metric':-float('inf'),'best_state':None,'wait':0,'completed':False,
           'signature':signature,'sampler':None}
    if checkpoint.exists():
        saved=load_torch_checkpoint(checkpoint)
        if saved['signature']!=signature: raise ValueError('resume input/configuration mismatch')
        restore_payload(scorer,saved['model'])
        if saved['completed']: return scorer
        optimizer=torch.optim.Adam(scorer.network.parameters(),lr=scorer.learning_rate)
        optimizer.load_state_dict(saved['optimizer'])
        for values in optimizer.state.values():
            for key,value in values.items():
                if isinstance(value,torch.Tensor) and key!='step': values[key]=value.to(scorer.device)
        torch.set_rng_state(saved['torch_rng'])
        if hasattr(scorer,'_mask_generator') and saved.get('mask_rng') is not None:
            scorer._mask_generator.set_state(saved['mask_rng'])
        if torch.cuda.is_available() and saved.get('cuda_rng') is not None:
            torch.cuda.set_rng_state_all(saved['cuda_rng'])
        state={k:v for k,v in saved.items() if k not in ('model','optimizer','torch_rng','cuda_rng','mask_rng')}

    def save(sampler):
        state['sampler']={'nodes':sorted(sampler.seen_nodes),'edges':sorted(sampler.seen_edges),
                          'rng':sampler.generator.get_state()}
        save_torch_checkpoint(checkpoint,{**state,'model':model_payload(scorer),
            'optimizer':optimizer.state_dict(),'torch_rng':torch.get_rng_state(),
            'cuda_rng':torch.cuda.get_rng_state_all() if torch.cuda.is_available() else None,
            'mask_rng':scorer._mask_generator.get_state() if hasattr(scorer,'_mask_generator') else None})

    while state['epoch']<scorer.epochs:
        epoch=state['epoch']
        sampler=(PlausibleNegativeSampler(scorer.seed+epoch,hard_rate=scorer.hard_negative_rate)
                 if hasattr(scorer,'hard_negative_rate') else FastTemporalSampler(scorer.seed+epoch))
        if state['next_batch']==0:
            scorer.reset_state(); state['loss_sum']=0.; state['loss_count']=0
        else:
            sampler.seen_nodes.update(state['sampler']['nodes'])
            sampler.observe_edges(tuple(x) for x in state['sampler']['edges'])
            sampler.generator.set_state(state['sampler']['rng'])
        optimizer.zero_grad(); pending=[]
        for i in range(state['next_batch'],len(train)):
            batch=train[i]; scorer.network.train()
            mask={'mask_technique':scorer._should_mask()} if hasattr(scorer,'_should_mask') else {}
            positive=scorer._normal_logits(batch,**mask)
            loss=F.binary_cross_entropy_with_logits(positive,torch.ones_like(positive))
            negative=negative_batch(batch,sampler)
            if negative is not None:
                logits=scorer._normal_logits(negative,**mask)
                loss=loss+F.binary_cross_entropy_with_logits(logits,torch.zeros_like(logits))
            if hasattr(scorer,'_technique_loss'):
                technique_loss=scorer._technique_loss(batch,epoch)
                if technique_loss is not None:loss=loss+scorer.grl_weight*technique_loss
            pending.append(loss)
            state['loss_sum']+=float(loss.detach()); state['loss_count']+=1
            scorer._observe_training(batch)
            sampler.observe_edges((e.source_host,e.destination_host) for e in batch.events.events)
            if len(pending)==32 or i==len(train)-1:
                torch.stack(pending).mean().backward()
                torch.nn.utils.clip_grad_norm_(scorer.network.parameters(),1.0,error_if_nonfinite=True)
                optimizer.step(); optimizer.zero_grad(); pending.clear()
                detach=getattr(scorer,'_detach_memory',None) or scorer._detach_online_state
                detach(); state['steps']+=1; state['next_batch']=i+1
                deadline=float(os.environ.get('STAR_TGN_DEADLINE','inf'))
                interrupt=(interrupt_after_steps is not None and state['steps']>=interrupt_after_steps) or time.time()>deadline
                if state['steps']%checkpoint_every==0 or interrupt or i==len(train)-1: save(sampler)
                if interrupt: raise TrainingInterrupted('checkpoint saved before runtime/interruption limit')
        mean_loss=state['loss_sum']/state['loss_count']
        metric=validation_ap(scorer,train,validation) if validation else -mean_loss
        scorer.training_losses.append(mean_loss)
        if metric>state['best_metric']:
            state['best_metric']=metric
            state['best_state']={k:v.detach().cpu().clone() for k,v in scorer.network.state_dict().items()}
            state['wait']=0
        else: state['wait']+=1
        state['epoch']+=1; state['next_batch']=0
        print(json.dumps({'model':scorer.model_name,'epoch':state['epoch'],'loss':mean_loss,
                          'selection_metric':metric,'best':state['best_metric']}),flush=True)
        save(sampler)
        if state['wait']>=patience: break
    scorer.network.load_state_dict(state['best_state']); scorer.reset_state(); scorer.network.eval()
    state['completed']=True; save(sampler); scorer.save(work/'expert.pt')
    return scorer


def collect_expert_scores(graph,sequence,batches):
    graph.reset_state(); sequence.reset_state(); gs=[]; ss=[]
    for b in clean_batches(batches):
        gs.extend(graph.score_before_observe(b)); ss.extend(sequence.score_before_observe(b))
        graph.observe(b); sequence.observe(b)
    return np.asarray(gs),np.asarray(ss)


def fusion_cache(model, train, validation):
    model.reset_state(); sampler=FastTemporalSampler(model.seed)
    inputs=[]; targets=[]
    for batch in clean_batches(train):
        inputs.append(model.fusion_inputs(batch)); targets.extend([0.]*len(batch.events.events))
        negative=negative_batch(batch,sampler)
        if negative is not None:
            inputs.append(model.fusion_inputs(negative)); targets.extend([1.]*len(negative.events.events))
        model.observe(batch)
        sampler.observe_edges((e.source_host,e.destination_host) for e in batch.events.events)
    val=[]
    for batch in clean_batches(validation):
        val.append(model.fusion_inputs(batch)); model.observe(batch)
    return (np.vstack(inputs),np.asarray(targets,dtype=np.float32),
            np.vstack(val) if val else np.empty((0,model.input_dim),dtype=np.float32))


def fit_hybrid(model, train, validation, work_dir, patience):
    work=Path(work_dir) if work_dir else Path(tempfile.mkdtemp(prefix='star-hybrid-'))
    graph=TGAttentionScorer(model.seed,hidden_dim=model.hidden_dim,epochs=model.epochs,
        learning_rate=model.learning_rate,neighbor_limit=model.neighbor_limit,device=str(model.device))
    sequence=GRULinkScorer(model.seed,hidden_dim=model.hidden_dim,epochs=model.epochs,
        learning_rate=model.learning_rate,device=str(model.device))
    train_temporal_expert(graph,train,validation,work/'graph',patience)
    train_temporal_expert(sequence,train,validation,work/'sequence',patience)
    gs,ss=collect_expert_scores(graph,sequence,train)
    model.bind_experts(graph,sequence,gs,ss)
    train_fusion_head(model,train,validation,work/'head',patience)


def train_fusion_head(model, train, validation, work_dir, patience=3):
    require_cloud()
    if model.fusion=='average' or not model.use_sequence:
        model.reset_state(); return
    work=Path(work_dir); work.mkdir(parents=True,exist_ok=True)
    x,y,v=fusion_cache(model,train,validation)
    val_labels=np.asarray([e.label for b in validation for e in canonical_batch(b)[0].events.events])
    signature=hashlib.sha256(x.tobytes()+y.tobytes()+v.tobytes()+val_labels.tobytes()+str(patience).encode()+json.dumps(model.configuration(),sort_keys=True).encode()).hexdigest()
    checkpoint=work/'head.pt'; optimizer=torch.optim.Adam(model.head.parameters(),lr=model.learning_rate)
    state={'epoch':0,'best':-float('inf'),'wait':0,'best_state':copy.deepcopy(model.head.state_dict()),'completed':False}
    if checkpoint.exists():
        payload=load_torch_checkpoint(checkpoint)
        if payload['signature']!=signature: raise ValueError('fusion resume inputs/configuration mismatch')
        model.head.load_state_dict(payload['head']); optimizer.load_state_dict(payload['optimizer'])
        model.training_losses=payload['losses']; state=payload['state']
    xt=torch.as_tensor(x,device=model.device); yt=torch.as_tensor(y,device=model.device)
    while state['epoch']<model.epochs and not state['completed']:
        epoch=state['epoch']; rng=np.random.default_rng(model.seed+epoch)
        order=rng.permutation(len(y)); losses=[]; model.head.train()
        for start in range(0,len(y),2048):
            idx=torch.as_tensor(order[start:start+2048],device=model.device)
            score,_=model.fuse_tensor(xt[idx]); loss=F.binary_cross_entropy(score.clamp(1e-6,1-1e-6),yt[idx])
            optimizer.zero_grad(); loss.backward()
            torch.nn.utils.clip_grad_norm_(model.head.parameters(),1.,error_if_nonfinite=True)
            optimizer.step(); losses.append(float(loss.detach()))
        model.head.eval()
        with torch.no_grad():
            val_score=model.fuse_tensor(torch.as_tensor(v,device=model.device))[0].cpu().numpy() if len(v) else []
        metric=float(average_precision_score(val_labels,val_score)) if len(v) else -float(np.mean(losses))
        model.training_losses.append(float(np.mean(losses)))
        if metric>state['best']:
            state['best']=metric; state['wait']=0
            state['best_state']={k:t.detach().cpu().clone() for k,t in model.head.state_dict().items()}
        else: state['wait']+=1
        state['epoch']+=1
        state['completed']=state['epoch']>=model.epochs or state['wait']>=patience
        save_torch_checkpoint(checkpoint,{'signature':signature,'state':state,'head':model.head.state_dict(),
            'optimizer':optimizer.state_dict(),'losses':model.training_losses})
        print(json.dumps({'model':'STAR head','epoch':state['epoch'],'selection_metric':metric}),flush=True)
        if time.time()>float(os.environ.get('STAR_TGN_DEADLINE','inf')):
            raise TrainingInterrupted('fusion epoch checkpoint saved before deadline')
    model.head.load_state_dict(state['best_state']); model.head.eval(); model.reset_state()
    model.save(work/'hybrid.pt')
