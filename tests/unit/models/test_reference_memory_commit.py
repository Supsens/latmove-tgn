from collections import defaultdict
from types import SimpleNamespace

import numpy as np
import torch

from latmove_tgn.models.reference_memory_commit import attach_projected_memory_commit


def test_commit_reuses_projection_and_preserves_gradient():
    weight=torch.tensor(.7,requires_grad=True)
    stored=torch.zeros((4,2));times=torch.zeros(4)
    messages=defaultdict(list,{1:[('message',1)],2:[('message',1)]})
    memory=SimpleNamespace(last_update=times,get_last_update=lambda nodes:times[nodes])
    memory.set_memory=lambda nodes,value:stored.index_copy_(0,torch.tensor(nodes),value)
    network=SimpleNamespace(memory=memory,
        get_updated_memory=lambda nodes,messages:(weight*torch.ones((4,2)),torch.ones(4)))
    def should_not_recompute(*args):raise AssertionError('second batch-size-dependent projection was used')
    network.update_memory=should_not_recompute
    attach_projected_memory_commit(network)
    projected,_=network.get_updated_memory(list(range(4)),messages)
    network.update_memory(np.array([1,2,1]),messages)
    torch.testing.assert_close(stored[[1,2]],projected[[1,2]],rtol=0,atol=0)
    stored.sum().backward()
    assert weight.grad.item()==4
    assert times.tolist()==[0,1,1,0]
