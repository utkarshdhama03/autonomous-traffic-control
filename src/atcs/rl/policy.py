"""Shared actor-critic for any intersection shape; three variants from one class.

Actor (all variants): link features -> link embedding (shared MLP); each phase is scored from the
mean embedding of the links it serves, plus "is current", time in phase and the share of links it
serves. The same weights therefore work for any number of phases or approaches. Invalid (padding)
phases are masked out.

Variants:
* ``ippo``  - critic sees only the local intersection (mean link embedding + time).
* ``mappo`` - same actor; critic also sees the pooled network state (``global`` observation:
  mean and max of every intersection's summary). Used only for training targets.
* ``gat``   - IPPO whose actor also receives a message from neighbouring intersections: one
  scaled dot-product attention layer over the neighbours' summaries (plain PyTorch); the message
  is added to every phase's input.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
import torch
from torch import nn

from atcs.env.traffic_env import N_LINK_FEATURES, SUMMARY_DIM

OBS_KEYS = (
    "links",
    "link_mask",
    "phase_links",
    "action_mask",
    "phase",
    "time",
    "nbr",
    "nbr_mask",
    "global",
)
NEG = -1e9


@dataclass(frozen=True)
class PolicyConfig:
    hidden: int = 64
    variant: str = "ippo"  # ippo | mappo | gat
    value_norm: bool = False  # critic predicts returns normalised by running mean/std
    link_dim: int = N_LINK_FEATURES  # more with the forecast input
    forecast: str | None = None  # forecaster checkpoint the policy was trained with


def _mlp(i: int, h: int, o: int) -> nn.Sequential:
    return nn.Sequential(nn.Linear(i, h), nn.Tanh(), nn.Linear(h, h), nn.Tanh(), nn.Linear(h, o))


class PhasePolicy(nn.Module):
    ret_mean: torch.Tensor  # buffers, present only with value_norm
    ret_var: torch.Tensor
    ret_count: torch.Tensor

    def __init__(self, cfg: PolicyConfig = PolicyConfig()) -> None:
        super().__init__()
        if cfg.variant not in ("ippo", "mappo", "gat"):
            raise ValueError(f"unknown variant {cfg.variant}")
        h = cfg.hidden
        self.cfg = cfg
        self.link_enc = nn.Sequential(
            nn.Linear(cfg.link_dim, h), nn.Tanh(), nn.Linear(h, h), nn.Tanh()
        )
        msg = h if cfg.variant == "gat" else 0
        self.phase_head = _mlp(h + 4 + msg, h, 1)  # + is_current, time(2), share served
        crit_extra = h if cfg.variant == "mappo" else 0
        self.value_head = _mlp(h + 2 + crit_extra, h, 1)
        if cfg.variant == "mappo":
            self.global_enc = nn.Sequential(nn.Linear(2 * SUMMARY_DIM, h), nn.Tanh())
        if cfg.variant == "gat":
            self.nbr_enc = nn.Sequential(nn.Linear(SUMMARY_DIM, h), nn.Tanh())
            self.q = nn.Linear(h, h, bias=False)
            self.k = nn.Linear(h, h, bias=False)
            self.v = nn.Linear(h, h, bias=False)
        if cfg.value_norm:  # buffers: saved in the state dict, so workers and resume get them
            self.register_buffer("ret_mean", torch.zeros(()))
            self.register_buffer("ret_var", torch.ones(()))
            self.register_buffer("ret_count", torch.zeros((), dtype=torch.float64))
        with torch.no_grad():  # small initial logits: near-uniform start
            last = self.phase_head[-1]
            assert isinstance(last, nn.Linear)
            last.weight.mul_(0.01)

    def config_dict(self) -> dict[str, object]:
        return asdict(self.cfg)

    def value_scale(self) -> tuple[torch.Tensor, torch.Tensor]:
        """(mean, std) of the returns the critic is normalised by; (0, 1) when disabled."""
        if not self.cfg.value_norm:
            one = torch.ones((), device=next(self.parameters()).device)
            return one * 0.0, one
        std = self.ret_var.clamp(min=1e-8).sqrt().clamp(min=1e-2)
        return self.ret_mean, std

    @torch.no_grad()
    def update_value_stats(self, returns: torch.Tensor) -> None:
        """Merge a batch of return targets into the running mean/variance (exact, Chan et al.)."""
        if not self.cfg.value_norm or returns.numel() == 0:
            return
        x = returns.double()
        n_b, m_b = float(x.numel()), x.mean()
        v_b = x.var(unbiased=False)
        n_a = self.ret_count
        m_a, v_a = self.ret_mean.double(), self.ret_var.double()
        if float(n_a) == 0.0:
            v_a = torch.zeros_like(v_a)
        n = n_a + n_b
        delta = m_b - m_a
        self.ret_mean.copy_((m_a + delta * n_b / n).float())
        self.ret_var.copy_(((v_a * n_a + v_b * n_b + delta**2 * n_a * n_b / n) / n).float())
        self.ret_count.copy_(n)

    def embed(self, b: dict[str, torch.Tensor]) -> torch.Tensor:
        return self.link_enc(b["links"]) * b["link_mask"].unsqueeze(-1)  # [B, L, H]

    @staticmethod
    def pooled(b: dict[str, torch.Tensor], emb: torch.Tensor) -> torch.Tensor:
        return emb.sum(1) / b["link_mask"].sum(-1, keepdim=True).clamp(min=1.0)

    def message(self, b: dict[str, torch.Tensor], emb: torch.Tensor) -> torch.Tensor:
        """Attention over neighbour summaries; zero when an intersection has no neighbours."""
        self_h = self.pooled(b, emb)  # [B, H]
        nb = self.nbr_enc(b["nbr"])  # [B, K, H]
        mask = b["nbr_mask"]  # [B, K]
        scores = (self.q(self_h).unsqueeze(1) * self.k(nb)).sum(-1) / self.cfg.hidden**0.5
        scores = scores.masked_fill(mask < 0.5, NEG)
        w = torch.softmax(scores, dim=-1) * (mask.sum(-1, keepdim=True) > 0)
        return (w.unsqueeze(-1) * self.v(nb)).sum(1)  # [B, H]

    def logits(self, b: dict[str, torch.Tensor], emb: torch.Tensor) -> torch.Tensor:
        served = b["phase_links"]  # [B, P, L]
        count = served.sum(-1, keepdim=True)  # [B, P, 1]
        agg = torch.bmm(served, emb) / count.clamp(min=1.0)  # [B, P, H]
        n_links = b["link_mask"].sum(-1).clamp(min=1.0)[:, None, None]
        p = served.shape[1]
        t = b["time"].unsqueeze(1).expand(-1, p, -1)  # [B, P, 2]
        parts = [agg, b["phase"].unsqueeze(-1), t, count / n_links]
        if self.cfg.variant == "gat":
            parts.append(self.message(b, emb).unsqueeze(1).expand(-1, p, -1))
        logits = self.phase_head(torch.cat(parts, dim=-1)).squeeze(-1)  # [B, P]
        return logits.masked_fill(b["action_mask"] < 0.5, NEG)

    def value(self, b: dict[str, torch.Tensor], emb: torch.Tensor) -> torch.Tensor:
        parts = [self.pooled(b, emb), b["time"]]
        if self.cfg.variant == "mappo":
            parts.append(self.global_enc(b["global"]))
        v = self.value_head(torch.cat(parts, dim=-1)).squeeze(-1)
        if self.cfg.value_norm:  # head output is normalised; return values in reward units
            mean, std = self.value_scale()
            v = v * std + mean
        return v

    def forward(self, b: dict[str, torch.Tensor]) -> tuple[torch.Tensor, torch.Tensor]:
        emb = self.embed(b)
        return self.logits(b, emb), self.value(b, emb)


def to_tensors(
    obs: list[dict[str, np.ndarray]], device: torch.device | str = "cpu"
) -> dict[str, torch.Tensor]:
    return {
        k: torch.as_tensor(np.stack([o[k] for o in obs]), dtype=torch.float32, device=device)
        for k in OBS_KEYS
    }


def pad_batch(arrays: list[dict[str, np.ndarray]]) -> dict[str, np.ndarray]:
    """Concatenate per-episode arrays from different networks, zero-padding links/phases."""
    lmax = max(a["links"].shape[1] for a in arrays)
    pmax = max(a["phase_links"].shape[1] for a in arrays)
    out: dict[str, list[np.ndarray]] = {k: [] for k in arrays[0]}
    for a in arrays:
        n, lp, pp = a["links"].shape[0], a["links"].shape[1], a["phase_links"].shape[1]
        for k, v in a.items():
            if k == "links":
                v = np.pad(v, ((0, 0), (0, lmax - lp), (0, 0)))
            elif k == "link_mask":
                v = np.pad(v, ((0, 0), (0, lmax - lp)))
            elif k == "phase_links":
                v = np.pad(v, ((0, 0), (0, pmax - pp), (0, lmax - lp)))
            elif k in ("action_mask", "phase"):
                v = np.pad(v, ((0, 0), (0, pmax - pp)))
            assert len(v) == n
            out[k].append(v)
    return {k: np.concatenate(v) for k, v in out.items()}
