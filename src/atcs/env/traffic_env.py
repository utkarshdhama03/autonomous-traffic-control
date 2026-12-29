"""PettingZoo ParallelEnv: one agent per signalised intersection.

Each ``step`` is one decision interval (5 s by default). Actions are green-phase indices; they are
fed to the *same* ``SignalLayer`` the baselines use (through ``ExternalController``), so the
learned policy also passes manual override, emergency priority and the safety shield.

Observation per agent (padded to the network's largest signal, masks mark real entries):
    links        [L, 5]  queue, approaching, first-vehicle wait, downstream occupancy, green now
    link_mask    [L]     1 for real links
    phase_links  [P, L]  1 if the phase gives green to the link
    action_mask  [P]     1 for real (selectable) phases (int8)
    phase        [P]     one-hot current (or target) phase
    time         [2]     time in phase / max green, in transition
    nbr          [K, S]  summaries of neighbouring intersections (graph-attention actor)
    nbr_mask     [K]     1 for real neighbours
    global       [2S]    mean and max of all intersections' summaries (MAPPO critic only)
A summary (S = 12) is the mean and max of an intersection's link features plus its time features.

Reward per agent: -(mean normalised queue on incoming lanes) - penalty x (share of outgoing lanes
at least ``blocked_threshold`` full), then mixed with the mean of neighbouring intersections:
r = (1 - w) r_own + w mean(r_neighbours).

Episode end: network drained -> terminated. Time cap or ``horizon`` -> truncated (bootstrap the
value). Gridlock -> terminated with a terminal penalty equal to the current reward continued,
discounted, until the cap, so stopping early is never a relief.
"""

from __future__ import annotations

import functools
import shutil
import tempfile
from pathlib import Path
from typing import Any, ClassVar

import gymnasium
import numpy as np
import sumolib
from pettingzoo import ParallelEnv

from atcs.config import EnvSpec, ScenarioSpec, load_scenario
from atcs.controllers.base import Controller
from atcs.networks.build import build_network
from atcs.scenarios.demand import build_demand
from atcs.signals.layer import SignalLayer
from atcs.signals.network_signals import NetworkSignals, TLSInfo, load_network_signals
from atcs.signals.observation import IntersectionObs
from atcs.sim.runner import EpisodeResult, SimRunner

N_LINK_FEATURES = 5
N_FORECAST_FEATURES = 2  # optional extra input, see EnvSpec.forecast


def encode_obs(
    info: TLSInfo, o: IntersectionObs, max_links: int, max_phases: int, max_green: float
) -> dict[str, np.ndarray]:
    """Fixed-size, masked encoding of one intersection's observation (see module docstring)."""
    lp, pp = max_links, max_phases
    n, p = info.n_links, info.n_phases
    feats = o.link_features()
    links = np.zeros((lp, feats.shape[1]), np.float32)
    links[:n] = feats
    link_mask = np.zeros(lp, np.float32)
    link_mask[:n] = 1
    phase_links = np.zeros((pp, lp), np.float32)
    phase_links[:p, :n] = info.phase_links
    action_mask = np.zeros(pp, np.int8)
    action_mask[:p] = 1
    phase = np.zeros(pp, np.float32)
    phase[o.phase] = 1
    t = np.array([o.time_in_phase / max_green, float(o.in_transition)], np.float32)
    return {
        "links": links,
        "link_mask": link_mask,
        "phase_links": phase_links,
        "action_mask": action_mask,
        "phase": phase,
        "time": t,
    }


SUMMARY_DIM = 2 * N_LINK_FEATURES + 2
MAX_NEIGHBORS = 8  # more neighbours than this are truncated (sorted by id)


def summary(e: dict[str, np.ndarray]) -> np.ndarray:
    real = e["links"][e["link_mask"] > 0][:, :N_LINK_FEATURES]
    if len(real) == 0:
        real = np.zeros((1, N_LINK_FEATURES), np.float32)
    return np.concatenate([real.mean(0), real.max(0), e["time"]]).astype(np.float32)


def add_context(enc: dict[str, dict[str, np.ndarray]], neighbors: dict[str, list[str]]) -> None:
    """Add neighbour summaries and the network summary to every agent's encoded observation."""
    sums = {a: summary(e) for a, e in enc.items()}
    stack = np.stack(list(sums.values()))
    glob = np.concatenate([stack.mean(0), stack.max(0)]).astype(np.float32)
    for a, e in enc.items():
        nbr = np.zeros((MAX_NEIGHBORS, SUMMARY_DIM), np.float32)
        mask = np.zeros(MAX_NEIGHBORS, np.float32)
        for k, b in enumerate([b for b in neighbors.get(a, []) if b in sums][:MAX_NEIGHBORS]):
            nbr[k] = sums[b]
            mask[k] = 1
        e["nbr"], e["nbr_mask"], e["global"] = nbr, mask, glob


def empty_context(e: dict[str, np.ndarray]) -> None:
    e["nbr"] = np.zeros((MAX_NEIGHBORS, SUMMARY_DIM), np.float32)
    e["nbr_mask"] = np.zeros(MAX_NEIGHBORS, np.float32)
    e["global"] = np.zeros(2 * SUMMARY_DIM, np.float32)


class ExternalController(Controller):
    """Returns whatever the environment last set as actions."""

    name = "external"

    def __init__(self) -> None:
        self.pending: dict[str, int] = {}
        self.last_obs: dict[str, IntersectionObs] = {}

    def act(self, obs: dict[str, IntersectionObs], t: float) -> dict[str, int]:
        self.last_obs = obs
        return dict(self.pending)


class TrafficSignalEnv(ParallelEnv):
    metadata: ClassVar[dict[str, Any]] = {"name": "atcs_traffic_v0", "render_modes": []}

    def __init__(self, spec: EnvSpec, scenario: ScenarioSpec | None = None) -> None:
        self.spec = spec
        self.scenarios = [scenario] if scenario else [load_scenario(p) for p in spec.scenarios]
        nets = {sc.network for sc in self.scenarios}
        if len(nets) != 1:
            raise ValueError("all scenarios of one env must share a network")
        self.net_file = build_network(self.scenarios[0].network)
        self.ns: NetworkSignals = load_network_signals(self.net_file)
        self.possible_agents = self.ns.ids
        self.max_links = max(i.n_links for i in self.ns.tls.values())
        self.max_phases = max(i.n_phases for i in self.ns.tls.values())
        self.neighbors = self.ns.neighbors()
        self.link_dim = N_LINK_FEATURES + (N_FORECAST_FEATURES if spec.forecast else 0)
        self._net = sumolib.net.readNet(str(self.net_file))
        self.runner: SimRunner | None = None
        self.layer: SignalLayer | None = None
        self.result: EpisodeResult | None = None
        self._work: Path | None = None
        self._rng = np.random.default_rng(0)
        self.scenario: ScenarioSpec = self.scenarios[0]
        self.agents: list[str] = []

    # ------------------------------------------------------------------ spaces
    @functools.cache  # noqa: B019 - spaces are fixed per env
    def observation_space(self, agent: str) -> gymnasium.spaces.Dict:
        lp, pp = self.max_links, self.max_phases
        box = gymnasium.spaces.Box
        return gymnasium.spaces.Dict(
            {
                "links": box(0.0, np.inf, (lp, self.link_dim), np.float32),
                "link_mask": box(0.0, 1.0, (lp,), np.float32),
                "phase_links": box(0.0, 1.0, (pp, lp), np.float32),
                "action_mask": box(0, 1, (pp,), np.int8),
                "phase": box(0.0, 1.0, (pp,), np.float32),
                "time": box(0.0, np.inf, (2,), np.float32),
                "nbr": box(-np.inf, np.inf, (MAX_NEIGHBORS, SUMMARY_DIM), np.float32),
                "nbr_mask": box(0.0, 1.0, (MAX_NEIGHBORS,), np.float32),
                "global": box(-np.inf, np.inf, (2 * SUMMARY_DIM,), np.float32),
            }
        )

    @functools.cache  # noqa: B019
    def action_space(self, agent: str) -> gymnasium.spaces.Discrete:
        return gymnasium.spaces.Discrete(self.max_phases)

    # ------------------------------------------------------------------ obs / reward
    def _encode(self, o: IntersectionObs) -> dict[str, np.ndarray]:
        return encode_obs(
            self.ns.tls[o.tls], o, self.max_links, self.max_phases, self.spec.shield.max_green
        )

    def _encode_all(
        self, obs: dict[str, IntersectionObs], agents: list[str]
    ) -> dict[str, dict[str, np.ndarray]]:
        enc = {a: self._encode(obs[a]) for a in agents}
        add_context(enc, self.neighbors)
        return enc

    def _local_reward(self, o: IntersectionObs) -> float:
        rs = self.spec.reward
        # each incoming / outgoing lane counted once
        in_q: dict[int, float] = {}
        for i in range(len(o.queue)):
            in_q[int(o.in_lane_idx[i])] = o.queue[i] / o.in_cap[i]
        info = self.ns.tls[o.tls]
        out_occ: dict[str, float] = {}
        for i, links in enumerate(info.links):
            out_occ[links[0].out_lane] = o.out_count[i] / o.out_cap[i]
        queue = float(np.mean(list(in_q.values()))) if in_q else 0.0
        blocked = (
            float(np.mean([v >= rs.blocked_threshold for v in out_occ.values()]))
            if out_occ
            else 0.0
        )
        return -queue - rs.blocked_penalty * blocked

    def _rewards(self, obs: dict[str, IntersectionObs]) -> dict[str, float]:
        local = {a: self._local_reward(obs[a]) for a in self.agents}
        w = self.spec.reward.neighbor_weight
        out = {}
        for a in self.agents:
            nb = [local[b] for b in self.neighbors[a] if b in local]
            out[a] = (1 - w) * local[a] + w * float(np.mean(nb)) if nb else local[a]
        return out

    # ------------------------------------------------------------------ API
    def reset(
        self, seed: int | None = None, options: dict[str, Any] | None = None
    ) -> tuple[dict[str, dict[str, np.ndarray]], dict[str, dict[str, Any]]]:
        self.close()
        if seed is not None:
            self._rng = np.random.default_rng(seed)
            ep_seed = int(seed)
        else:
            ep_seed = int(self._rng.integers(0, 10_000))
        if options and "scenario" in options:
            self.scenario = next(s for s in self.scenarios if s.name == options["scenario"])
        else:
            self.scenario = self.scenarios[int(self._rng.integers(len(self.scenarios)))]
        self._work = Path(tempfile.mkdtemp(prefix="atcs_env_"))
        demand = build_demand(self.scenario, self._net, ep_seed, self._work / "d.rou.xml")
        self.runner = SimRunner(
            self.net_file,
            demand,
            self.spec.sim,
            ep_seed,
            self._work,
            demand_duration=self.scenario.demand.duration,
        )
        self.controller = ExternalController()
        self.controller.forecast_checkpoint = self.spec.forecast
        self.layer = SignalLayer(self.controller, self.spec.sim, self.spec.shield, ep_seed)
        self.runner.start()
        self.layer.on_start(self.runner)
        self.agents = list(self.possible_agents)
        self.episode_seed = ep_seed
        self.result = None
        # first decision happens at t=0: run the layer once to build observations
        self.layer.on_step(self.runner)
        self.runner.step()
        obs = self.layer.observations()
        self._last_obs = obs
        return self._encode_all(obs, self.agents), {a: {} for a in self.agents}

    def step(self, actions: dict[str, int]) -> tuple[Any, Any, Any, Any, Any]:
        assert self.runner is not None and self.layer is not None
        pending = {}
        for a, act in actions.items():
            n = self.ns.tls[a].n_phases
            # an invalid (masked) action means "keep the current phase"
            pending[a] = int(act) if 0 <= int(act) < n else self._last_obs[a].phase
        self.controller.pending = pending
        steps = round(self.spec.sim.decision_interval / self.spec.sim.step_length)
        # the layer decided at the start of this interval already; push the new request now
        self.layer.requests.update(pending)
        for _ in range(steps - 1):
            if self.runner.done:
                break
            self.layer.on_step(self.runner)
            self.runner.step()
        if not self.runner.done:
            self.layer.on_step(self.runner)  # decision point: controller.act sees new obs
            self.runner.step()
        obs = self.layer.observations()
        self._last_obs = obs
        rewards = self._rewards(obs)
        t = self.runner.time
        horizon_hit = self.spec.horizon is not None and t >= self.spec.horizon
        done = self.runner.done
        terminated = {a: False for a in self.agents}
        truncated = {a: False for a in self.agents}
        infos: dict[str, dict[str, Any]] = {a: {} for a in self.agents}
        if done or horizon_hit:
            drained = done and not self.runner.gridlock
            capped = done and self.runner.gridlock and t >= self.spec.sim.end_cap
            gridlocked = done and self.runner.gridlock and not capped
            if gridlocked:
                g = self.spec.reward.gridlock_gamma
                remaining = (self.spec.sim.end_cap - t) / self.spec.sim.decision_interval
                factor = (1 - g**remaining) / (1 - g)
                rewards = {a: r + r * factor for a, r in rewards.items()}
            for a in self.agents:
                terminated[a] = drained or gridlocked
                truncated[a] = not (drained or gridlocked)
                infos[a] = {"gridlock": bool(gridlocked), "time": t}
            self.result = self.runner.finish()
            self.runner = None
            self.agents = []
            encoded = self._encode_all(obs, list(terminated))
        else:
            encoded = self._encode_all(obs, self.agents)
        return encoded, rewards, terminated, truncated, infos

    def close(self) -> None:
        if self.runner is not None:
            self.runner.close()
            self.runner = None
        if self._work is not None:
            shutil.rmtree(self._work, ignore_errors=True)
            self._work = None
