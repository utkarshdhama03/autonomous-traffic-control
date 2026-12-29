"""Toy multi-agent problem with a known best policy, same observation layout as the real env.

Each agent has 2-4 phases (padded to 4), each serving 2 links. Every step one phase per agent is
"hot": its links show a queue of 1, the others 0 (plus small noise). Reward 1 for choosing the hot
phase, else 0. Best policy: always pick the hot phase (return 1 per step); a uniformly random
policy gets 1 / n_phases. Episodes are truncated after ``length`` steps.
"""

from __future__ import annotations

import functools
from typing import Any, ClassVar

import gymnasium
import numpy as np
from pettingzoo import ParallelEnv

from atcs.env.traffic_env import MAX_NEIGHBORS, N_LINK_FEATURES, SUMMARY_DIM, empty_context

MAX_P = 4
LINKS_PER_PHASE = 2


class HotPhaseToyEnv(ParallelEnv):
    metadata: ClassVar[dict[str, Any]] = {"name": "atcs_toy_v0", "render_modes": []}

    def __init__(self, n_agents: int = 4, length: int = 20, seed: int = 0) -> None:
        rng = np.random.default_rng(seed)
        self.possible_agents = [f"a{i}" for i in range(n_agents)]
        self.n_phases = {a: int(rng.integers(2, MAX_P + 1)) for a in self.possible_agents}
        self.length = length
        self.max_links = MAX_P * LINKS_PER_PHASE
        self.agents: list[str] = []
        self._rng = rng

    @functools.cache  # noqa: B019
    def observation_space(self, agent: str) -> gymnasium.spaces.Dict:
        box = gymnasium.spaces.Box
        lp = self.max_links
        return gymnasium.spaces.Dict(
            {
                "links": box(-np.inf, np.inf, (lp, N_LINK_FEATURES), np.float32),
                "link_mask": box(0.0, 1.0, (lp,), np.float32),
                "phase_links": box(0.0, 1.0, (MAX_P, lp), np.float32),
                "action_mask": box(0, 1, (MAX_P,), np.int8),
                "phase": box(0.0, 1.0, (MAX_P,), np.float32),
                "time": box(0.0, np.inf, (2,), np.float32),
                "nbr": box(-np.inf, np.inf, (MAX_NEIGHBORS, SUMMARY_DIM), np.float32),
                "nbr_mask": box(0.0, 1.0, (MAX_NEIGHBORS,), np.float32),
                "global": box(-np.inf, np.inf, (2 * SUMMARY_DIM,), np.float32),
            }
        )

    @functools.cache  # noqa: B019
    def action_space(self, agent: str) -> gymnasium.spaces.Discrete:
        return gymnasium.spaces.Discrete(MAX_P)

    def _obs(self, a: str) -> dict[str, np.ndarray]:
        p = self.n_phases[a]
        lp = self.max_links
        links = np.zeros((lp, N_LINK_FEATURES), np.float32)
        links[:, 0] = self._rng.normal(0, 0.05, lp)
        hot = self.hot[a]
        links[hot * LINKS_PER_PHASE : (hot + 1) * LINKS_PER_PHASE, 0] += 1.0
        link_mask = np.zeros(lp, np.float32)
        link_mask[: p * LINKS_PER_PHASE] = 1
        links *= link_mask[:, None]
        phase_links = np.zeros((MAX_P, lp), np.float32)
        for q in range(p):
            phase_links[q, q * LINKS_PER_PHASE : (q + 1) * LINKS_PER_PHASE] = 1
        mask = np.zeros(MAX_P, np.int8)
        mask[:p] = 1
        phase = np.zeros(MAX_P, np.float32)
        phase[self.current[a]] = 1
        e: dict[str, np.ndarray] = {
            "links": links,
            "link_mask": link_mask,
            "phase_links": phase_links,
            "action_mask": mask,
            "phase": phase,
            "time": np.zeros(2, np.float32),
        }
        empty_context(e)
        return e

    def _draw(self) -> None:
        self.hot = {a: int(self._rng.integers(self.n_phases[a])) for a in self.agents}

    def reset(
        self, seed: int | None = None, options: dict[str, Any] | None = None
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        if seed is not None:
            self._rng = np.random.default_rng(seed)
        self.agents = list(self.possible_agents)
        self.t = 0
        self.current = {a: 0 for a in self.agents}
        self._draw()
        return {a: self._obs(a) for a in self.agents}, {a: {} for a in self.agents}

    def step(self, actions: dict[str, int]) -> tuple[Any, Any, Any, Any, Any]:
        rewards = {a: float(int(actions[a]) == self.hot[a]) for a in self.agents}
        for a in self.agents:
            if 0 <= int(actions[a]) < self.n_phases[a]:
                self.current[a] = int(actions[a])
        self.t += 1
        self._draw()
        obs = {a: self._obs(a) for a in self.agents}
        done = self.t >= self.length
        term = {a: False for a in self.agents}
        trunc = {a: done for a in self.agents}
        infos: dict[str, dict[str, Any]] = {a: {} for a in self.agents}
        if done:
            self.agents = []
        return obs, rewards, term, trunc, infos
