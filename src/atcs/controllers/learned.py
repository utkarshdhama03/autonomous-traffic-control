"""Frozen learned policy as a normal controller (same interface and path as the baselines)."""

from __future__ import annotations

from pathlib import Path

import torch

from atcs.controllers.base import Controller, ControllerContext
from atcs.env.traffic_env import add_context, encode_obs
from atcs.rl.policy import to_tensors
from atcs.rl.ppo import load_policy
from atcs.signals.network_signals import NetworkSignals
from atcs.signals.observation import IntersectionObs


class LearnedController(Controller):
    """Greedy (argmax) action of a frozen checkpoint. Reported experiments use frozen policies."""

    name = "ppo"

    def __init__(self, checkpoint: str | Path) -> None:
        torch.set_num_threads(1)
        self.checkpoint = Path(checkpoint)
        self.policy = load_policy(self.checkpoint)
        self.forecast_checkpoint = self.policy.cfg.forecast

    def reset(self, ns: NetworkSignals, ctx: ControllerContext) -> None:
        super().reset(ns, ctx)
        self.max_links = max(i.n_links for i in ns.tls.values())
        self.max_phases = max(i.n_phases for i in ns.tls.values())
        self.neighbors = ns.neighbors()

    def act(self, obs: dict[str, IntersectionObs], t: float) -> dict[str, int]:
        ids = sorted(obs)
        enc = {
            i: encode_obs(
                self.ns.tls[i], obs[i], self.max_links, self.max_phases, self.ctx.shield.max_green
            )
            for i in ids
        }
        add_context(enc, self.neighbors)
        with torch.no_grad():
            logits, _ = self.policy(to_tensors([enc[i] for i in ids]))
        act = logits.argmax(-1).tolist()
        return {i: int(a) for i, a in zip(ids, act, strict=True)}
