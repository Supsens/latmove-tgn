"""Numerically consistent commit of the official TGN's projected memory.

Upstream projects all pending nodes, then recomputes the same GRU for only
active nodes. Different GEMM batch sizes can differ slightly in float32. Reuse
the already-computed projection instead of weakening its consistency assertion.
The reference files, equations, trainable parameters and strict-time queries
are unchanged. The adapter records this integration patch in run provenance.
"""
import numpy as np


def attach_projected_memory_commit(network):
    project=network.get_updated_memory
    original_commit=network.update_memory
    projected={}

    def get_updated_memory(nodes,messages):
        result=project(nodes,messages)
        projected['value']=result
        return result

    def update_memory(nodes,messages):
        value=projected.pop('value',None)
        if value is None:return original_commit(nodes,messages)
        active=[int(node) for node in np.unique(nodes) if len(messages[node])]
        if not active:return
        memory,last_update=value
        if not (network.memory.get_last_update(active)<=last_update[active]).all().item():
            raise ValueError('reference memory commit would move backwards in time')
        network.memory.set_memory(active,memory[active])
        network.memory.last_update[active]=last_update[active]

    network.get_updated_memory=get_updated_memory
    network.update_memory=update_memory
