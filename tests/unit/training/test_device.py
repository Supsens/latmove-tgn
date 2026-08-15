import pytest
import torch

from latmove_tgn.training.device import resolve_torch_device


def test_cpu_request_stays_on_cpu(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(torch.cuda, "is_available", lambda: True)
    assert resolve_torch_device("cpu").type == "cpu"


def test_auto_uses_cuda_when_available(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(torch.cuda, "is_available", lambda: True)
    assert resolve_torch_device("auto").type == "cuda"


def test_auto_falls_back_to_cpu(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    assert resolve_torch_device("auto").type == "cpu"


def test_cuda_request_fails_closed_without_gpu(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    with pytest.raises(RuntimeError, match="no GPU is available"):
        resolve_torch_device("cuda")


@pytest.mark.skipif(not torch.cuda.is_available(), reason="CUDA required")
def test_tgn_fit_uses_gpu() -> None:
    from latmove_tgn.models.tgn import TGNScorer
    from tests.unit.models.neural_helpers import neural_batches

    scorer = TGNScorer(seed=42, epochs=1, device="cuda")
    scorer.fit(neural_batches())
    assert scorer.network is not None
    assert next(scorer.network.parameters()).device.type == "cuda"
