from latmove_tgn.models.tgn import TGNScorer
from tests.unit.models.neural_helpers import neural_batches


def test_ablation_flags_do_not_change_training_event_signature() -> None:
    batches = neural_batches()
    expected = TGNScorer.event_signature(batches)
    variants = (
        TGNScorer(seed=42, use_time_encoding=False),
        TGNScorer(seed=42, use_memory=False),
        TGNScorer(seed=42, use_edge_features=False),
    )
    assert all(model.event_signature(batches) == expected for model in variants)
    assert variants[0].ablation_flags == {
        "time_encoding": False,
        "memory": True,
        "edge_features": True,
    }
    assert variants[1].ablation_flags["memory"] is False
    assert variants[2].ablation_flags["edge_features"] is False


def test_tgn_tiny_training_loss_decreases() -> None:
    model = TGNScorer(
        seed=42,
        hidden_dim=8,
        epochs=30,
        learning_rate=0.03,
    )
    model.fit(neural_batches())
    assert model.training_losses[-1] < model.training_losses[0]


def test_tgn_recurrent_message_and_memory_modules_receive_temporal_loss_gradients() -> None:
    model = TGNScorer(
        seed=42,
        hidden_dim=8,
        epochs=1,
        learning_rate=0.03,
    )
    model.fit(neural_batches())

    assert model.network is not None
    message_gradient = model.network.message_projection[0].weight.grad
    memory_gradient = model.network.memory_updater.weight_ih.grad
    assert message_gradient is not None
    assert memory_gradient is not None
    assert float(message_gradient.norm()) > 0.0
    assert float(memory_gradient.norm()) > 0.0
