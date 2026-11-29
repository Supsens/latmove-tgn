"""Cloud optimizer/checkpoint loop for the pinned official TGN reference."""
import copy
import hashlib
import json
import os
import tempfile
import time
from pathlib import Path

import torch
from torch.nn import functional as F

from latmove_tgn.training.checkpoint import load_torch_checkpoint,save_torch_checkpoint
from latmove_tgn.training.cloud_guard import require_cloud
from latmove_tgn.training.hybrid_trainer import FastTemporalSampler,TrainingInterrupted,clean_batches,model_payload,training_signature,validation_ap


def train_official_reference(model,batches,validation,work_dir,patience=3,checkpoint_every=256):
    require_cloud();train=clean_batches(batches)
    signature=hashlib.sha256((training_signature(train,model)+training_signature(validation,model)
        +str([e.label for b in validation for e in b.events.events])+str(patience)).encode()).hexdigest()
    work=Path(work_dir) if work_dir else Path(tempfile.mkdtemp(prefix='official-tgn-'))
    work.mkdir(parents=True,exist_ok=True);checkpoint=work/'training.pt'
    optimizer=torch.optim.Adam(model.network.parameters(),lr=model.learning_rate)
    state={'epoch':0,'next_batch':0,'steps':0,'loss_sum':0.,'loss_count':0,'best':-float('inf'),
           'best_state':None,'wait':0,'completed':False,'sampler':None}
    if checkpoint.exists():
        payload=load_torch_checkpoint(checkpoint)
        if payload['signature']!=signature:raise ValueError('reference resume inputs changed')
        save_torch_checkpoint(work/'restore.pt',payload['model']);loaded=type(model).load(work/'restore.pt')
        model.__dict__.update(loaded.__dict__);state=payload['state']
        if state['completed']:return model
        optimizer=torch.optim.Adam(model.network.parameters(),lr=model.learning_rate);optimizer.load_state_dict(payload['optimizer'])
        torch.set_rng_state(payload['torch_rng'])

    def save(sampler):
        state['sampler']={'nodes':sorted(sampler.seen_nodes),'edges':sorted(sampler.seen_edges),'rng':sampler.generator.get_state()}
        save_torch_checkpoint(checkpoint,{'signature':signature,'state':state,'model':model_payload(model),
            'optimizer':optimizer.state_dict(),'torch_rng':torch.get_rng_state()})

    while state['epoch']<model.epochs:
        sampler=FastTemporalSampler(model.seed+state['epoch'])
        if state['next_batch']==0:
            model.reset_state();state['loss_sum']=0.;state['loss_count']=0
        else:
            sampler.seen_nodes.update(state['sampler']['nodes']);sampler.observe_edges(tuple(x) for x in state['sampler']['edges'])
            sampler.generator.set_state(state['sampler']['rng'])
        for i in range(state['next_batch'],len(train)):
            batch=train[i];destinations=[];valid=[]
            current={(e.source_host,e.destination_host) for e in batch.events.events}
            for e in batch.events.events:
                try:destination=sampler.sample(e.source_host,e.destination_host,1)[0]
                except ValueError:destination=e.destination_host
                destinations.append(destination);valid.append((e.source_host,destination) not in current)
            optimizer.zero_grad();positive,negative=model.train_probabilities(batch,destinations)
            loss=F.binary_cross_entropy(positive.clamp(1e-6,1-1e-6),torch.ones_like(positive))
            mask=torch.tensor(valid,device=model.device)
            if mask.any():loss=loss+F.binary_cross_entropy(negative[mask].clamp(1e-6,1-1e-6),torch.zeros_like(negative[mask]))
            loss.backward();torch.nn.utils.clip_grad_norm_([p for p in model.network.parameters() if p.requires_grad and p.is_leaf],1.,error_if_nonfinite=True)
            optimizer.step();model.network.memory.detach_memory()
            sampler.observe_edges((e.source_host,e.destination_host) for e in batch.events.events)
            state['steps']+=1;state['next_batch']=i+1;state['loss_sum']+=float(loss.detach());state['loss_count']+=1
            interrupted=time.time()>float(os.environ.get('STAR_TGN_DEADLINE','inf'))
            if state['steps']%checkpoint_every==0 or interrupted:save(sampler)
            if interrupted:raise TrainingInterrupted('official reference checkpoint saved')
        metric=validation_ap(model,train,validation) if validation else -state['loss_sum']/state['loss_count']
        model.training_losses.append(state['loss_sum']/state['loss_count'])
        if metric>state['best']:
            state['best']=metric;state['wait']=0;state['best_state']=copy.deepcopy(model.network.state_dict())
        else:state['wait']+=1
        state['epoch']+=1;state['next_batch']=0
        state['completed']=state['epoch']>=model.epochs or state['wait']>=patience
        if state['completed']:model.network.load_state_dict(state['best_state']);model.reset_state()
        save(sampler)
        print(json.dumps({'model':'official_tgn','epoch':state['epoch'],'selection_metric':metric}),flush=True)
        if state['completed']:break
    model.save(work/'expert.pt');return model
