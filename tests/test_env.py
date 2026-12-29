from __future__ import annotations

import numpy as np
from pettingzoo.test import parallel_api_test

from atcs.config import DemandSpec, EnvSpec, NetworkSpec, ScenarioSpec, SimSpec
from atcs.env.traffic_env import TrafficSignalEnv


def _env(rows: int = 2, cols: int = 2, horizon: float | None = 300.0) -> TrafficSignalEnv:
    sc = ScenarioSpec(
        name="env_test",
        network=NetworkSpec(rows=rows, cols=cols, block_length=150),
        demand=DemandSpec(rate_veh_per_hour=1200, duration=600, profile=[(0.0, 1), (600.0, 1)]),
    )
    return TrafficSignalEnv(EnvSpec(sim=SimSpec(end_cap=1200), horizon=horizon), scenario=sc)


def test_pettingzoo_parallel_api() -> None:
    env = _env()
    parallel_api_test(env, num_cycles=40)
    env.close()


def test_episode_runs_to_truncation_with_masks() -> None:
    env = _env(horizon=200.0)
    obs, _ = env.reset(seed=10_020)
    assert set(obs) == set(env.possible_agents)
    steps = 0
    while env.agents:
        acts = {a: int(np.flatnonzero(obs[a]["action_mask"])[-1]) for a in env.agents}
        obs, rew, term, trunc, _ = env.step(acts)
        steps += 1
        assert all(r <= 0 for r in rew.values())
    assert steps == 40  # 200 s / 5 s
    assert all(trunc.values()) and not any(term.values())


def test_full_episode_drains_and_terminates() -> None:
    env = _env(rows=1, cols=1, horizon=None)
    env.reset(seed=10_021)
    term = {}
    while env.agents:
        _, _, term, _, _ = env.step({a: 0 for a in env.agents})
    assert env.result is not None and env.result.summary["n_unfinished"] == 0
    assert all(term.values())
