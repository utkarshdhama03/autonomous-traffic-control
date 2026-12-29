"""Own PPO trainer for parameter-shared multi-agent signal control.

Workers (spawn processes; libsumo allows one simulation per process) each run whole episodes with
a CPU copy of the policy and return per-agent transitions with GAE advantages. Truncation (time
limit / horizon) bootstraps from the value of the final observation; termination does not.
The learner runs clipped-PPO updates on the pooled batch.

Run folder ``runs/train/<name>/``: config.yaml, meta.json, history.csv, tb/ (TensorBoard),
checkpoints/last.pt (+ iter_XXXX.pt). Re-running the same command resumes from last.pt.
"""

from __future__ import annotations

import json
import multiprocessing as mp
import platform
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import torch
import yaml
from torch.distributions import Categorical

from atcs.config import TrainSpec
from atcs.env.traffic_env import N_FORECAST_FEATURES, N_LINK_FEATURES
from atcs.rl.policy import OBS_KEYS, PhasePolicy, PolicyConfig, pad_batch, to_tensors
from atcs.seeds import TRAIN_BLOCK, seeds_for

TRAIN_ROOT = Path("runs") / "train"


# ----------------------------------------------------------------------------- env factory
def policy_config(spec: TrainSpec) -> PolicyConfig:
    forecast = spec.env.forecast if spec.env else None
    return PolicyConfig(
        hidden=spec.ppo.hidden,
        variant=spec.variant,
        value_norm=spec.ppo.value_norm,
        link_dim=N_LINK_FEATURES + (N_FORECAST_FEATURES if forecast else 0),
        forecast=forecast,
    )


def scenario_for_episode(spec: TrainSpec, ep_seed: int) -> str | None:
    """Training mixes networks: each episode draws one scenario (deterministic in the seed)."""
    if spec.env is None or len(spec.env.scenarios) <= 1:
        return spec.env.scenarios[0] if spec.env and spec.env.scenarios else None
    rng = np.random.default_rng([ep_seed, 0x5CE7])
    return spec.env.scenarios[int(rng.integers(len(spec.env.scenarios)))]


def make_env(spec: TrainSpec, scenario: str | None = None) -> Any:
    if spec.toy is not None:
        from atcs.rl.toy import HotPhaseToyEnv

        return HotPhaseToyEnv(spec.toy.n_agents, spec.toy.length, seed=spec.seed)
    from atcs.config import load_scenario
    from atcs.env.traffic_env import TrafficSignalEnv

    assert spec.env is not None
    if scenario is None:
        return TrafficSignalEnv(spec.env)
    return TrafficSignalEnv(spec.env, scenario=load_scenario(scenario))


# ----------------------------------------------------------------------------- rollouts
_ENVS: dict[tuple[str, str | None], Any] = {}


def _worker_init() -> None:
    torch.set_num_threads(1)


def collect_episode(args: tuple[str, dict[str, Any], int, bool]) -> dict[str, Any]:
    """Run one episode; return flat per-agent-step arrays with advantages and returns."""
    spec_json, state, ep_seed, greedy = args
    spec = TrainSpec.model_validate_json(spec_json)
    scenario = scenario_for_episode(spec, ep_seed)
    env_key = (spec_json, scenario)
    if env_key not in _ENVS:
        for old in [k for k in _ENVS if k[0] != spec_json]:
            _ENVS.pop(old).close()
        _ENVS[env_key] = make_env(spec, scenario)
    env = _ENVS[env_key]
    policy = PhasePolicy(policy_config(spec))
    policy.load_state_dict(state)
    policy.eval()
    gen = torch.Generator().manual_seed(ep_seed)
    obs, _ = env.reset(seed=ep_seed)
    traj: dict[str, list[dict[str, Any]]] = {a: [] for a in env.possible_agents}
    t0 = time.perf_counter()
    while env.agents:
        agents = list(env.agents)
        batch = to_tensors([obs[a] for a in agents])
        with torch.no_grad():
            logits, values = policy(batch)
            dist = Categorical(logits=logits)
            if greedy:
                act = logits.argmax(-1)
            else:
                act = torch.multinomial(dist.probs, 1, generator=gen).squeeze(-1)
            logp = dist.log_prob(act)
        actions = {a: int(act[i]) for i, a in enumerate(agents)}
        nobs, rew, term, trunc, _ = env.step(actions)
        final_v: dict[str, float] = {}
        ended = [a for a in agents if term[a] or trunc[a]]
        if ended:
            boot = [a for a in ended if trunc[a] and not term[a]]
            if boot:
                with torch.no_grad():
                    _, v_end = policy(to_tensors([nobs[a] for a in boot]))
                final_v = {a: float(v_end[i]) for i, a in enumerate(boot)}
        for i, a in enumerate(agents):
            traj[a].append(
                {
                    "obs": obs[a],
                    "action": int(act[i]),
                    "logp": float(logp[i]),
                    "value": float(values[i]),
                    "reward": float(rew[a]),
                    "terminal": bool(term[a]),
                    "truncated": bool(trunc[a]),
                    "boot": final_v.get(a, 0.0),
                }
            )
        obs = nobs
    wall = time.perf_counter() - t0
    gamma, lam = spec.ppo.gamma, spec.ppo.lam
    out: dict[str, list[Any]] = {
        k: [] for k in (*OBS_KEYS, "action", "logp", "adv", "ret", "value")
    }
    ep_returns = []
    for steps in traj.values():
        last = steps[-1]
        adv = gae(
            np.array([x["reward"] for x in steps], np.float64),
            np.array([x["value"] for x in steps], np.float64),
            0.0 if last["terminal"] else last["boot"],
            gamma,
            lam,
        )
        ep_returns.append(sum(s["reward"] for s in steps))
        for k, s in enumerate(steps):
            for key in OBS_KEYS:
                out[key].append(s["obs"][key])
            out["action"].append(s["action"])
            out["logp"].append(s["logp"])
            out["value"].append(s["value"])
            out["adv"].append(adv[k])
            out["ret"].append(adv[k] + s["value"])
    arrays = {k: np.asarray(v) for k, v in out.items()}
    stats: dict[str, Any] = {
        "seed": ep_seed,
        "scenario": scenario,
        "return_per_agent": float(np.mean(ep_returns)),
        "steps": int(max(len(s) for s in traj.values())),
        "wall_s": wall,
    }
    result = getattr(env, "result", None)
    if result is not None:
        for key in ("mean_time_in_system", "mean_waiting", "gridlock", "n_unfinished"):
            stats[key] = result.summary[key]
    return {"arrays": arrays, "stats": stats}


def gae(
    rewards: np.ndarray, values: np.ndarray, final_value: float, gamma: float, lam: float
) -> np.ndarray:
    """Generalised advantage estimates for one agent's episode. ``final_value`` is V(s_T) for a
    truncated episode (bootstrap) and 0 for a terminated one."""
    n = len(rewards)
    adv = np.zeros(n, np.float32)
    nxt = final_value
    acc = 0.0
    for k in range(n - 1, -1, -1):
        delta = rewards[k] + gamma * nxt - values[k]
        acc = delta + gamma * lam * acc
        adv[k] = acc
        nxt = values[k]
    return adv


# ----------------------------------------------------------------------------- trainer
def pick_device(pref: str) -> torch.device:
    if pref == "cuda" or (pref == "auto" and torch.cuda.is_available()):
        return torch.device("cuda")
    return torch.device("cpu")


def _with_defaults(old: Any, new: Any) -> Any:
    """``old`` plus settings added to the config since, at their defaults (off)."""
    if not isinstance(old, dict) or not isinstance(new, dict):
        return old
    out = {k: _with_defaults(v, new.get(k)) for k, v in old.items()}
    for k in new.keys() - old.keys():
        if new[k] not in (None, False):
            return {**out, "_unknown": k}  # a new setting is switched on: not the same run
        out[k] = new[k]
    return out


class PPOTrainer:
    def __init__(self, spec: TrainSpec, root: Path = TRAIN_ROOT) -> None:
        self.spec = spec
        self.dir = root / spec.name
        self.ckpt_dir = self.dir / "checkpoints"
        self.device = pick_device(spec.device)
        torch.manual_seed(spec.seed)
        self.policy = PhasePolicy(policy_config(spec)).to(self.device)
        if spec.init_from:
            start = torch.load(spec.init_from, map_location=self.device, weights_only=True)
            self.policy.load_state_dict(start["model"])
        self.opt = torch.optim.Adam(self.policy.parameters(), lr=spec.ppo.lr, eps=1e-5)
        self.iteration = 0
        self.history: list[dict[str, Any]] = []
        self.rng = np.random.default_rng(spec.seed)

    # ------------------------------------------------------------- checkpoints
    def save(self, tag: str | None = None) -> Path:
        self.ckpt_dir.mkdir(parents=True, exist_ok=True)
        state = {
            "iteration": self.iteration,
            "model": self.policy.state_dict(),
            "optimizer": self.opt.state_dict(),
            "torch_rng": torch.get_rng_state(),
            "np_rng": self.rng.bit_generator.state,
            "spec": self.spec.model_dump(mode="json"),
            "policy_config": self.policy.config_dict(),
        }
        tmp = self.ckpt_dir / "last.tmp"
        torch.save(state, tmp)
        tmp.replace(self.ckpt_dir / "last.pt")
        if tag:
            torch.save(state, self.ckpt_dir / f"{tag}.pt")
        return self.ckpt_dir / "last.pt"

    def try_resume(self) -> bool:
        path = self.ckpt_dir / "last.pt"
        if not path.exists():
            return False
        state = torch.load(path, map_location=self.device, weights_only=True)
        # a run may be renamed or extended, but nothing else may change
        same = {k: v for k, v in state["spec"].items() if k not in ("name", "iterations")}
        mine = self.spec.model_dump(mode="json", exclude={"name", "iterations"})
        if _with_defaults(same, mine) != mine:
            raise ValueError(f"{path} was written with a different config; use a new name")
        self.policy.load_state_dict(state["model"])
        self.opt.load_state_dict(state["optimizer"])
        torch.set_rng_state(state["torch_rng"].cpu())
        self.rng.bit_generator.state = state["np_rng"]
        self.iteration = int(state["iteration"])
        hist = self.dir / "history.csv"
        if hist.exists():
            df = pd.read_csv(hist)
            df = df[df.iteration <= self.iteration]
            self.history = [{str(k): v for k, v in r.items()} for r in df.to_dict("records")]
        return True

    # ------------------------------------------------------------- update
    def update(self, batch: dict[str, np.ndarray]) -> dict[str, float]:
        p = self.spec.ppo
        dev = self.device
        t = {k: torch.as_tensor(batch[k], dtype=torch.float32, device=dev) for k in OBS_KEYS}
        act = torch.as_tensor(batch["action"], dtype=torch.long, device=dev)
        old_logp = torch.as_tensor(batch["logp"], dtype=torch.float32, device=dev)
        adv = torch.as_tensor(batch["adv"], dtype=torch.float32, device=dev)
        ret = torch.as_tensor(batch["ret"], dtype=torch.float32, device=dev)
        adv = (adv - adv.mean()) / (adv.std() + 1e-8)
        self.policy.update_value_stats(ret)  # no-op unless value_norm
        _, v_std = self.policy.value_scale()
        n = len(act)
        stats: dict[str, list[float]] = {k: [] for k in ("pl", "vl", "ent", "kl", "clipfrac")}
        for _ in range(p.epochs):
            perm = torch.as_tensor(self.rng.permutation(n), device=dev)
            for s in range(0, n, p.minibatch):
                idx = perm[s : s + p.minibatch]
                mb = {k: v[idx] for k, v in t.items()}
                logits, values = self.policy(mb)
                dist = Categorical(logits=logits)
                logp = dist.log_prob(act[idx])
                ratio = torch.exp(logp - old_logp[idx])
                a = adv[idx]
                pl = -torch.min(ratio * a, ratio.clamp(1 - p.clip, 1 + p.clip) * a).mean()
                vl = (((values - ret[idx]) / v_std) ** 2).mean()  # v_std = 1 without value_norm
                ent = dist.entropy().mean()
                loss = pl + p.vf_coef * vl - p.ent_coef * ent
                self.opt.zero_grad()
                loss.backward()
                torch.nn.utils.clip_grad_norm_(self.policy.parameters(), p.max_grad_norm)
                self.opt.step()
                with torch.no_grad():
                    stats["pl"].append(float(pl))
                    stats["vl"].append(float(vl))
                    stats["ent"].append(float(ent))
                    stats["kl"].append(float((old_logp[idx] - logp).mean()))
                    stats["clipfrac"].append(float(((ratio - 1).abs() > p.clip).float().mean()))
        return {k: float(np.mean(v)) for k, v in stats.items()}

    # ------------------------------------------------------------- loop
    def episode_seeds(self, iteration: int) -> list[int]:
        """Each training seed sees its own traffic, so the spread between seeds is real."""
        k = self.spec.episodes_per_iter
        start = self.spec.seed * TRAIN_BLOCK + (iteration * k) % (TRAIN_BLOCK - k)
        return seeds_for("train", k, start)

    def write_meta(self) -> None:
        from atcs.evaluation.runner import git_info, package_versions

        self.dir.mkdir(parents=True, exist_ok=True)
        (self.dir / "config.yaml").write_text(
            yaml.safe_dump(self.spec.model_dump(mode="json"), sort_keys=False), encoding="utf-8"
        )
        meta_path = self.dir / "meta.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
        meta.setdefault("sessions", []).append(
            {
                **git_info(),
                "start_iteration": self.iteration,
                "device": str(self.device),
                "python": platform.python_version(),
                "packages": package_versions(),
            }
        )
        meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")

    def train(self, max_iterations: int | None = None, log: bool = True) -> list[dict[str, Any]]:
        from torch.utils.tensorboard import SummaryWriter

        resumed = self.try_resume()
        self.write_meta()
        if not resumed:  # the untrained policy, kept as a reference for evaluation
            self.save("iter_0000")
        if log:
            print(
                f"{self.dir}: {'resumed at' if resumed else 'starting'} iteration "
                f"{self.iteration}, device {self.device}",
                flush=True,
            )
        writer = SummaryWriter(str(self.dir / "tb"))
        spec_json = self.spec.model_dump_json()
        ctx = mp.get_context("spawn")
        target = (
            self.spec.iterations
            if max_iterations is None
            else min(self.spec.iterations, self.iteration + max_iterations)
        )
        workers = min(self.spec.workers, self.spec.episodes_per_iter)
        with ctx.Pool(workers, initializer=_worker_init) as pool:
            while self.iteration < target:
                t0 = time.perf_counter()
                state = {k: v.detach().cpu() for k, v in self.policy.state_dict().items()}
                seeds = self.episode_seeds(self.iteration)
                eps = pool.map(collect_episode, [(spec_json, state, s, False) for s in seeds])
                t1 = time.perf_counter()
                batch = pad_batch([e["arrays"] for e in eps])
                upd = self.update(batch)
                t2 = time.perf_counter()
                self.iteration += 1
                ep_stats = pd.DataFrame([e["stats"] for e in eps])
                row: dict[str, Any] = {
                    "iteration": self.iteration,
                    "samples": len(batch["action"]),
                    "return_per_agent": float(ep_stats.return_per_agent.mean()),
                    "rollout_s": t1 - t0,
                    "update_s": t2 - t1,
                    **upd,
                }
                for k in ("mean_time_in_system", "mean_waiting", "gridlock"):
                    if k in ep_stats:
                        row[k] = float(ep_stats[k].astype(float).mean())
                self.history.append(row)
                for k, v in row.items():
                    if k != "iteration":
                        writer.add_scalar(k, v, self.iteration)
                pd.DataFrame(self.history).to_csv(self.dir / "history.csv", index=False)
                tag = (
                    f"iter_{self.iteration:04d}"
                    if self.iteration % self.spec.checkpoint_every == 0
                    else None
                )
                self.save(tag)
                if log:
                    print(
                        f"iter {self.iteration:4d} ret {row['return_per_agent']:.3f} "
                        + (
                            f"tis {row['mean_time_in_system']:.1f} "
                            if "mean_time_in_system" in row
                            else ""
                        )
                        + f"ent {upd['ent']:.3f} kl {upd['kl']:.4f} "
                        f"rollout {row['rollout_s']:.1f}s update {row['update_s']:.2f}s",
                        flush=True,
                    )
        writer.close()
        return self.history


def load_policy(checkpoint: str | Path, device: str = "cpu") -> PhasePolicy:
    state = torch.load(checkpoint, map_location=device, weights_only=True)
    policy = PhasePolicy(PolicyConfig(**state["policy_config"]))
    policy.load_state_dict(state["model"])
    policy.eval()
    return policy
