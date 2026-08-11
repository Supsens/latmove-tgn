"""Safe local PyTorch checkpoint helpers."""

from pathlib import Path
from typing import cast

import torch


def save_torch_checkpoint(path: Path, payload: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    torch.save(payload, temporary)
    temporary.replace(path)


def load_torch_checkpoint(path: Path) -> dict[str, object]:
    raw = torch.load(path, map_location="cpu", weights_only=True)
    if not isinstance(raw, dict):
        raise ValueError("checkpoint root must be a mapping")
    return cast(dict[str, object], raw)
