"""Resolve the actual training device from configuration."""

from typing import Literal

import torch

RequestedDevice = Literal["auto", "cpu", "cuda"]


def resolve_torch_device(requested: RequestedDevice) -> torch.device:
    """Map auto/cpu/cuda to a concrete torch device, failing closed for CUDA."""

    if requested == "cpu":
        return torch.device("cpu")
    if requested == "cuda":
        if not torch.cuda.is_available():
            raise RuntimeError("CUDA was requested but no GPU is available")
        return torch.device("cuda")
    return torch.device("cuda" if torch.cuda.is_available() else "cpu")


def cuda_device_name() -> str | None:
    try:
        if not torch.cuda.is_available():
            return None
        return torch.cuda.get_device_name(0)
    except (AssertionError, RuntimeError):
        return None
