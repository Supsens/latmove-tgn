"""Compact TGN: node memory, time encoding, last-neighbor aggregation (vectorized)."""

from __future__ import annotations

import torch
import torch.nn as nn
import torch.nn.functional as F


class TimeEncode(nn.Module):
    def __init__(self, dim: int) -> None:
        super().__init__()
        self.dim = dim
        w = 1.0 / (10.0 ** torch.linspace(0, 9, dim))
        self.register_buffer("w", w)

    def forward(self, t: torch.Tensor) -> torch.Tensor:
        t = t.clamp(min=0).unsqueeze(-1)
        return torch.cos(t * self.w)


class TGN(nn.Module):
    def __init__(
        self,
        n_nodes: int,
        feat_dim: int,
        mem_dim: int = 64,
        time_dim: int = 16,
        neighbor_k: int = 10,
    ) -> None:
        super().__init__()
        self.n_nodes = n_nodes
        self.feat_dim = feat_dim
        self.mem_dim = mem_dim
        self.neighbor_k = neighbor_k
        self.time_enc = TimeEncode(time_dim)
        self.msg_mlp = nn.Sequential(
            nn.Linear(mem_dim * 2 + time_dim + feat_dim, mem_dim),
            nn.ReLU(),
            nn.Linear(mem_dim, mem_dim),
        )
        self.cell = nn.GRUCell(mem_dim, mem_dim)
        self.embed_mlp = nn.Sequential(
            nn.Linear(mem_dim * 2, mem_dim),
            nn.ReLU(),
        )
        self.edge_head = nn.Sequential(
            nn.Linear(mem_dim * 2 + time_dim + feat_dim, 64),
            nn.ReLU(),
            nn.Dropout(0.1),
            nn.Linear(64, 1),
        )
        self.mal_head = nn.Sequential(
            nn.Linear(mem_dim * 2 + time_dim + feat_dim, 64),
            nn.ReLU(),
            nn.Dropout(0.1),
            nn.Linear(64, 1),
        )
        self.register_buffer("memory", torch.zeros(n_nodes, mem_dim))
        self.register_buffer("last_t", torch.zeros(n_nodes))
        self.register_buffer("last_nbr", torch.zeros(n_nodes, dtype=torch.long))

    def reset_state(self) -> None:
        self.memory.zero_()
        self.last_t.zero_()
        self.last_nbr.zero_()

    def _embed(self, nodes: torch.Tensor) -> torch.Tensor:
        mem = self.memory[nodes]
        nbr = self.memory[self.last_nbr[nodes]]
        return self.embed_mlp(torch.cat([mem, nbr], dim=-1))

    def _pair_repr(self, src: torch.Tensor, dst: torch.Tensor, t: torch.Tensor, feat: torch.Tensor) -> torch.Tensor:
        z_s = self._embed(src)
        z_d = self._embed(dst)
        dt = self.time_enc((t - torch.minimum(self.last_t[src], self.last_t[dst])).clamp(min=0))
        return torch.cat([z_s, z_d, dt, feat], dim=-1)

    def score(self, src: torch.Tensor, dst: torch.Tensor, t: torch.Tensor, feat: torch.Tensor) -> dict[str, torch.Tensor]:
        rep = self._pair_repr(src, dst, t, feat)
        real_logit = self.edge_head(rep).squeeze(-1)
        mal_logit = self.mal_head(rep).squeeze(-1)
        anomaly = 1.0 - torch.sigmoid(real_logit)
        mal = torch.sigmoid(mal_logit)
        risk = 0.45 * anomaly + 0.55 * mal
        return {
            "real_logit": real_logit,
            "mal_logit": mal_logit,
            "anomaly": anomaly,
            "mal": mal,
            "risk": risk,
        }

    @torch.no_grad()
    def observe(self, src: torch.Tensor, dst: torch.Tensor, t: torch.Tensor, feat: torch.Tensor) -> None:
        self._update_memory(src, dst, t, feat)

    def _update_memory(self, src: torch.Tensor, dst: torch.Tensor, t: torch.Tensor, feat: torch.Tensor) -> None:
        dt_s = self.time_enc((t - self.last_t[src]).clamp(min=0))
        dt_d = self.time_enc((t - self.last_t[dst]).clamp(min=0))
        msg_s = self.msg_mlp(torch.cat([self.memory[src], self.memory[dst], dt_s, feat], dim=-1))
        msg_d = self.msg_mlp(torch.cat([self.memory[dst], self.memory[src], dt_d, feat], dim=-1))
        mem_s = self.cell(msg_s, self.memory[src])
        mem_d = self.cell(msg_d, self.memory[dst])
        mem = self.memory.clone()
        last = self.last_t.clone()
        nbr = self.last_nbr.clone()
        mem[src] = mem_s
        mem[dst] = mem_d
        last[src] = torch.maximum(last[src], t)
        last[dst] = torch.maximum(last[dst], t)
        nbr[src] = dst
        nbr[dst] = src
        self.memory.copy_(mem)
        self.last_t.copy_(last)
        self.last_nbr.copy_(nbr)

    def train_step(
        self,
        src: torch.Tensor,
        dst: torch.Tensor,
        t: torch.Tensor,
        feat: torch.Tensor,
        y: torch.Tensor,
        neg_dst: torch.Tensor,
    ) -> dict[str, torch.Tensor]:
        pos = self.score(src, dst, t, feat)
        neg = self.score(src, neg_dst, t, feat)
        lp = F.binary_cross_entropy_with_logits(
            torch.cat([pos["real_logit"], neg["real_logit"]]),
            torch.cat([torch.ones_like(pos["real_logit"]), torch.zeros_like(neg["real_logit"])]),
        )
        pos_w = torch.where(
            y > 0,
            torch.full_like(y, 12.0, dtype=pos["mal_logit"].dtype),
            torch.ones_like(y, dtype=pos["mal_logit"].dtype),
        )
        mal = F.binary_cross_entropy_with_logits(pos["mal_logit"], y.float(), weight=pos_w)
        loss = lp + mal
        with torch.no_grad():
            self._update_memory(src, dst, t, feat)
        return {"loss": loss, "lp": lp, "mal": mal, "risk": pos["risk"]}
