"""Learned projection of causal authentication-event features."""

from typing import cast

from torch import Tensor, nn


class MessageEncoder(nn.Module):
    """Project numeric/categorical causal features into a shared hidden space."""

    def __init__(self, feature_dim: int, hidden_dim: int) -> None:
        super().__init__()
        self.projection = nn.Sequential(
            nn.Linear(feature_dim, hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, hidden_dim),
        )

    def forward(self, features: Tensor) -> Tensor:
        return cast(Tensor, self.projection(features))
