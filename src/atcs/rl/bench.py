"""Time one PPO update (4 epochs) on CPU and, if available, CUDA with a realistic batch."""

from __future__ import annotations

import time
from typing import Any

import numpy as np
import torch

from atcs.config import PPOSpec, ToySpec, TrainSpec
from atcs.env.traffic_env import N_LINK_FEATURES
from atcs.rl.ppo import PPOTrainer


def _batch(n: int, links: int = 16, phases: int = 4) -> dict[str, np.ndarray]:
    rng = np.random.default_rng(0)
    pl = np.zeros((n, phases, links), np.float32)
    for q in range(phases):
        pl[:, q, q * (links // phases) : (q + 1) * (links // phases)] = 1
    return {
        "links": rng.random((n, links, N_LINK_FEATURES)).astype(np.float32),
        "link_mask": np.ones((n, links), np.float32),
        "phase_links": pl,
        "action_mask": np.ones((n, phases), np.float32),
        "phase": np.eye(phases, dtype=np.float32)[rng.integers(0, phases, n)],
        "time": rng.random((n, 2)).astype(np.float32),
        "action": rng.integers(0, phases, n),
        "logp": np.full(n, -np.log(phases), np.float32),
        "adv": rng.normal(size=n).astype(np.float32),
        "ret": rng.normal(size=n).astype(np.float32),
    }


def bench_updates(samples: int) -> list[dict[str, Any]]:
    rows = []
    batch = _batch(samples)
    devices = ["cpu"] + (["cuda"] if torch.cuda.is_available() else [])
    for dev in devices:
        for hidden in (64, 128):
            spec = TrainSpec(name="bench", toy=ToySpec(), ppo=PPOSpec(hidden=hidden))
            spec = spec.model_copy(update={"device": dev})
            tr = PPOTrainer(spec)
            tr.update(_batch(4096))  # warm-up
            if dev == "cuda":
                torch.cuda.synchronize()
            t0 = time.perf_counter()
            tr.update(batch)
            if dev == "cuda":
                torch.cuda.synchronize()
            rows.append(
                {
                    "device": dev,
                    "hidden": hidden,
                    "samples": samples,
                    "update_s": round(time.perf_counter() - t0, 3),
                    "torch_threads": torch.get_num_threads(),
                }
            )
    return rows
