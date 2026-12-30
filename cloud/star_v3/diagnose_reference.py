"""Reproduce the reference assertion from its saved optimizer checkpoint in AWS."""
import json
import os
import shutil
from pathlib import Path

import numpy as np
import torch

from cloud.star_v3.run_matrix import load_data
from latmove_tgn.models.official_tgn import OfficialTGNScorer
from latmove_tgn.training.checkpoint import load_torch_checkpoint,save_torch_checkpoint
from latmove_tgn.training.official_trainer_v3 import train_official_reference
from latmove_tgn.training.cloud_guard import require_cloud

require_cloud();torch.set_num_threads(1)
root=Path('/opt/star-v3/results')
work=root/'diagnostic-reference';work.mkdir(exist_ok=True)
source=root/'shared-expert-cache/official_tgn/782662b257b135d6a7fd/training.pt'
shutil.copy2(source,work/'training.pt')
payload=load_torch_checkpoint(work/'training.pt')
print(json.dumps({'state':{k:v for k,v in payload['state'].items() if k not in ('best_state','sampler')},'config':payload['model']['configuration']}),flush=True)
save_torch_checkpoint(work/'model.pt',payload['model'])
model=OfficialTGNScorer.load(work/'model.pt')
data,_=load_data(root/'004-synthetic/authchain/background-20261107/DCOM')
original_build=OfficialTGNScorer._build_network


def instrument(self):
    original_build(self)
    network=self.network;get_original=network.get_updated_memory;update_original=network.update_memory
    before={}
    def get_updated(nodes,messages):
        result=get_original(nodes,messages);before['expected']=result[0].detach().clone()
        return result
    def update(nodes,messages):
        update_original(nodes,messages)
        expected=before.get('expected')
        if expected is not None:
            actual=network.memory.get_memory(nodes).detach();expected=expected[nodes]
            if not torch.allclose(expected,actual,atol=1e-5):
                delta=(expected-actual).abs();finite=torch.isfinite(expected)&torch.isfinite(actual)
                record={'finite':bool(finite.all()),'max_abs_difference':float(delta.max()),
                    'expected_max':float(expected.abs().max()),'actual_max':float(actual.abs().max()),
                    'nodes':np.asarray(nodes).tolist(),'mismatches':int((~torch.isclose(expected,actual,atol=1e-5)).sum())}
                (work/'failure.json').write_text(json.dumps(record,indent=2));print(json.dumps(record),flush=True)
                save_torch_checkpoint(work/'failure-tensors.pt',{'expected':expected,'actual':actual})
    network.get_updated_memory=get_updated;network.update_memory=update


OfficialTGNScorer._build_network=instrument
try:train_official_reference(model,data['train'],data['validation'],work,patience=3)
except AssertionError as error:print('Reproduced: '+str(error),flush=True);raise
