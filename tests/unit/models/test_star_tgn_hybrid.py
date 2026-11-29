from dataclasses import replace
import numpy as np
import pytest
import torch

from latmove_tgn.contracts import EventBatch
from latmove_tgn.models.base import ModelBatch
from latmove_tgn.models.gru import GRULinkScorer
from latmove_tgn.models.tgn_attn import TGAttentionScorer
from latmove_tgn.models.star_tgn_hybrid import STARTGNHybridScorer
from tests.unit.models.neural_helpers import neural_batches


def initialized(mode='learned'):
    batches = neural_batches()
    graph = TGAttentionScorer(42, hidden_dim=8)
    sequence = GRULinkScorer(43, hidden_dim=8)
    graph._build(batches); sequence._build(batches)  # initialize only; no fit/optimizer
    scorer = STARTGNHybridScorer(42, hidden_dim=8, fusion=mode)
    scorer.bind_experts(graph, sequence, np.linspace(0, 1, 100), np.linspace(0, 1, 100))
    return scorer, batches


def test_fusion_is_convex_and_average_reuses_exact_experts():
    scorer, batches = initialized('average')
    scores = scorer.score_before_observe(batches[0])
    components = scorer.component_scores(batches[0])
    np.testing.assert_allclose(scores, (components['graph_score'] + components['sequence_score'])/2)
    assert components['gate'][0] == .5
    assert all(not p.requires_grad for expert in (scorer.graph, scorer.sequence)
               for p in expert.network.parameters())


def test_labels_do_not_affect_scores_or_risk():
    a, batches = initialized()
    b, _ = initialized()
    for batch in batches:
        changed = ModelBatch(EventBatch(tuple(replace(e,label=1) for e in batch.events.events)),batch.features)
        np.testing.assert_array_equal(a.score_before_observe(batch),b.score_before_observe(changed))
        a.observe(batch); b.observe(changed)
    assert a.risk.snapshot() == b.risk.snapshot()


def test_equal_time_permutation_and_unseen_host_replay(tmp_path):
    a, batches = initialized()
    b, _ = initialized()
    events = (replace(batches[0].events.events[0],event_id=10,source_host='NEW'),
              replace(batches[1].events.events[0],event_id=11,timestamp=1,source_host='NEW'))
    batch = ModelBatch(EventBatch(events),np.array([[.1,0],[.2,0]]))
    reverse = ModelBatch(EventBatch(events[::-1]),batch.features[::-1].copy())
    np.testing.assert_allclose(a.score_before_observe(batch),b.score_before_observe(reverse)[::-1])
    a.observe(batch); b.observe(reverse)
    np.testing.assert_allclose(a.score_before_observe(batches[2]),b.score_before_observe(batches[2]))
    checkpoint = tmp_path/'hybrid.pt'
    a.save(checkpoint)
    restored = STARTGNHybridScorer.load(checkpoint)
    np.testing.assert_allclose(a.score_before_observe(batches[2]),restored.score_before_observe(batches[2]))
    with pytest.raises(ValueError): a.observe(batch)


def test_gate_receives_gradients_without_backpropagating_to_experts():
    scorer, batches = initialized()
    features = scorer.fusion_inputs(batches[0])
    score, gate = scorer.fuse_tensor(torch.as_tensor(features))
    score.sum().backward()
    assert any(p.grad is not None and p.grad.abs().sum() > 0 for p in scorer.head.parameters())
    assert all(p.grad is None for expert in (scorer.graph,scorer.sequence) for p in expert.network.parameters())
    assert torch.all((gate >= 0) & (gate <= 1))


def test_training_refuses_this_windows_laptop():
    import platform
    if platform.system() != 'Windows': pytest.skip('Windows guard check')
    with pytest.raises(RuntimeError,match='cloud'):
        STARTGNHybridScorer(42).fit(neural_batches())


def test_hybrid_registry_and_frozen_average_control():
    from latmove_tgn.config import AppConfig,SubsetConfig
    from latmove_tgn.models.registry import create_model
    config=AppConfig(subset=SubsetConfig(end_time_seconds=100))
    for name in ['star_tgn_hybrid','tgn_gru_mean','star_tgn_hybrid_no_risk',
                 'star_tgn_hybrid_no_path','star_tgn_hybrid_no_sequence']:
        model=create_model(name,42,config)
        assert isinstance(model,STARTGNHybridScorer)
    assert create_model('tgn_gru_mean',42,config).fusion == 'average'


def test_no_flow_alias_requires_dataset_ablation_instead_of_silent_feature_reuse():
    from latmove_tgn.config import AppConfig,SubsetConfig
    from latmove_tgn.models.registry import create_model
    config=AppConfig(subset=SubsetConfig(end_time_seconds=100))
    with pytest.raises(ValueError,match='authentication-only dataset'):
        create_model('star_tgn_hybrid_no_flow',42,config)
