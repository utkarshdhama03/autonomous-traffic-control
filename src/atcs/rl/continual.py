"""Continuous learning with a promotion check and rollback.

The active policy keeps control and its weights never change. Each round: (1) the active policy
runs the recent traffic (train seeds) and is measured; (2) a copy is fine-tuned with PPO on the
same recent scenarios; (3) both run the same fixed validation episodes; (4) the copy becomes
active only if its mean time in system is lower with the whole paired 95 % interval below zero and
its gridlock rate is not higher. Every version stays on disk, so rollback only moves a pointer.

Reported experiments never use this: they load frozen checkpoints from ``results/policies``.
"""

from __future__ import annotations

import json
import shutil
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from atcs.config import ContinualSpec, ControllerSpec, EvalSpec
from atcs.evaluation.compare import BOOT_SEED, bootstrap_ci
from atcs.evaluation.runner import build_jobs, evaluate, run_jobs
from atcs.rl.ppo import PPOTrainer
from atcs.seeds import split_of

ROOT = Path("runs") / "continual"


class PolicyRegistry:
    """Numbered policy versions, one active; every decision is kept in ``registry.json``."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.file = folder / "registry.json"
        self.state: dict[str, Any] = {"active": None, "versions": [], "log": []}
        if self.file.exists():
            self.state = json.loads(self.file.read_text(encoding="utf-8"))

    def _save(self) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        tmp = self.file.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.state, indent=2), encoding="utf-8")
        tmp.replace(self.file)  # a crash leaves the old or the new file, never half of one

    def path(self, version: str) -> Path:
        return self.folder / f"{version}.pt"

    @property
    def active(self) -> Path:
        if self.state["active"] is None:
            raise ValueError("the registry has no active policy")
        return self.path(self.state["active"])

    def add(self, checkpoint: Path) -> str:
        version = f"v{len(self.state['versions']) + 1:04d}"
        self.folder.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(checkpoint, self.path(version))
        self.state["versions"].append(
            {"version": version, "parent": self.state["active"], "source": checkpoint.as_posix()}
        )
        self._save()
        return version

    def activate(self, version: str, why: str, **details: Any) -> None:
        if not self.path(version).exists():
            raise FileNotFoundError(self.path(version))
        self._note("activate", version, why, details)
        self.state["active"] = version
        self._save()

    def reject(self, version: str, why: str, **details: Any) -> None:
        self._note("reject", version, why, details)
        self._save()

    def rollback(self) -> str:
        """Back to the version that was active before the current one."""
        now = self.state["active"]
        parent = next(v["parent"] for v in self.state["versions"] if v["version"] == now)
        if parent is None:
            raise ValueError("there is no earlier version")
        self.activate(parent, f"rollback from {now}")
        return str(parent)

    def _note(self, what: str, version: str, why: str, details: dict[str, Any]) -> None:
        self.state["log"].append(
            {
                "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "event": what,
                "version": version,
                "replaces": self.state["active"],
                "why": why,
                **details,
            }
        )


def decide(episodes: pd.DataFrame) -> dict[str, Any]:
    """Promotion rule on paired episodes of the controllers ``active`` and ``candidate``."""
    w = episodes.pivot(
        index=["scenario", "seed"], columns="controller", values=["mean_time_in_system", "gridlock"]
    ).astype(float)
    if w.isna().any().any():
        raise ValueError("active and candidate must run the same episodes")
    tis, lock = w["mean_time_in_system"], w["gridlock"]
    diff = (tis.candidate - tis.active).to_numpy()
    mean, lo, hi = bootstrap_ci(diff, np.random.default_rng(BOOT_SEED))
    faster, safe = hi < 0, lock.candidate.mean() <= lock.active.mean()
    why = (
        "faster and no more gridlock"
        if faster and safe
        else "more gridlock"
        if not safe
        else "not clearly faster"
    )
    return {
        "promote": bool(faster and safe),
        "why": why,
        "episodes": len(diff),
        "active_time_in_system": float(tis.active.mean()),
        "candidate_time_in_system": float(tis.candidate.mean()),
        "difference": mean,
        "ci95": [lo, hi],
        "active_gridlock_rate": float(lock.active.mean()),
        "candidate_gridlock_rate": float(lock.candidate.mean()),
    }


class ContinualLearner:
    def __init__(self, spec: ContinualSpec, root: Path = ROOT) -> None:
        if any(split_of(s) != "train" for s in spec.recent_seeds):
            raise ValueError("recent traffic must use train seeds")
        self.spec = spec
        self.dir = root / spec.name
        self.registry = PolicyRegistry(self.dir / "registry")
        if self.registry.state["active"] is None:
            self.registry.activate(self.registry.add(Path(spec.start)), "first version")

    def _policy(self, label: str, checkpoint: Path) -> ControllerSpec:
        return ControllerSpec(name="ppo", label=label, params={"checkpoint": str(checkpoint)})

    def operate(self, round_no: int) -> dict[str, float]:
        """The active policy controls the recent traffic."""
        ev = EvalSpec(
            name="recent",
            scenarios=self.spec.recent,
            controllers=[self._policy("active", self.registry.active)],
            split="train",
            workers=self.spec.workers,
        )
        out = self.dir / f"round_{round_no}"
        jobs = build_jobs(ev, self.spec.recent_seeds, out, out / "scratch", False)
        df = pd.DataFrame(run_jobs(jobs, self.spec.workers))
        df.to_parquet(out / "recent.parquet")
        return {
            "time_in_system": float(df.mean_time_in_system.mean()),
            "gridlock_rate": float(df.gridlock.mean()),
        }

    def fine_tune(self, round_no: int) -> Path:
        t = self.spec.train
        assert t.env is not None
        spec = t.model_copy(
            update={
                "name": f"candidate_{round_no}",
                "init_from": self.registry.active.as_posix(),
                "env": t.env.model_copy(update={"scenarios": self.spec.recent}),
            }
        )
        trainer = PPOTrainer(spec, root=self.dir / "train")
        trainer.train()
        return trainer.ckpt_dir / "last.pt"

    def check_and_decide(self, candidate: Path) -> dict[str, Any]:
        version = self.registry.add(candidate)
        ev = EvalSpec(
            name=f"check_{version}",
            scenarios=self.spec.check,
            controllers=[
                self._policy("active", self.registry.active),
                self._policy("candidate", self.registry.path(version)),
            ],
            split="validation",
            n_seeds=self.spec.check_seeds,
            seed_offset=self.spec.check_offset,
            reference="active",
            workers=self.spec.workers,
        )
        run = evaluate(ev, runs_root=self.dir)
        d = decide(pd.read_parquet(run / "episodes.parquet"))
        why = d.pop("why")
        if d.pop("promote"):
            self.registry.activate(version, why, **d)
        else:
            self.registry.reject(version, why, **d)
        return dict(self.registry.state["log"][-1])

    def run(self) -> list[dict[str, Any]]:
        out = []
        done = len(list(self.dir.glob("round_*/result.json")))
        for r in range(done + 1, self.spec.rounds + 1):
            (self.dir / f"round_{r}").mkdir(parents=True, exist_ok=True)
            recent = self.operate(r)
            result = {"round": r, "recent": recent, **self.check_and_decide(self.fine_tune(r))}
            (self.dir / f"round_{r}" / "result.json").write_text(
                json.dumps(result, indent=2), encoding="utf-8"
            )
            out.append(result)
        return out
