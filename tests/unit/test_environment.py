from pathlib import Path

from latmove_tgn.evaluation.environment import environment_snapshot


def test_environment_separates_execution_device_from_cuda_capability(
    monkeypatch,
) -> None:
    monkeypatch.setattr("torch.cuda.is_available", lambda: True)

    snapshot = environment_snapshot(Path.cwd(), execution_device="cpu")

    assert snapshot["execution_device"] == "cpu"
    assert snapshot["cuda_available"] is True
    assert "torch_device" not in snapshot
