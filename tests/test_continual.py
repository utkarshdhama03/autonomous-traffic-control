from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest
import torch

from atcs.config import ContinualSpec, EnvSpec, PPOSpec, TrainSpec
from atcs.rl.continual import ContinualLearner, PolicyRegistry, decide


def _episodes(cand: list[float], lock: list[bool]) -> pd.DataFrame:
    rows = []
    for i, (c, g) in enumerate(zip(cand, lock, strict=True)):
        rows.append(("s", i, "active", 100.0 + i, False))
        rows.append(("s", i, "candidate", c, g))
    return pd.DataFrame(
        rows, columns=["scenario", "seed", "controller", "mean_time_in_system", "gridlock"]
    )


def test_promotion_rule() -> None:
    no = [False] * 6
    assert decide(_episodes([90.0 + i for i in range(6)], no))["promote"]
    assert not decide(_episodes([110.0 + i for i in range(6)], no))["promote"]
    # equal on average: no evidence, no promotion
    assert not decide(_episodes([90, 112, 92, 113, 94, 115], no))["promote"]
    # faster but it gridlocks once
    bad = decide(_episodes([90.0 + i for i in range(6)], [True, *no[1:]]))
    assert not bad["promote"] and bad["why"] == "more gridlock"


def test_registry_keeps_versions_and_rolls_back(tmp_path: Path) -> None:
    for n in "ab":
        (tmp_path / n).write_text(n)
    reg = PolicyRegistry(tmp_path / "r")
    reg.activate(reg.add(tmp_path / "a"), "first")
    with pytest.raises(ValueError):
        reg.rollback()
    v2 = reg.add(tmp_path / "b")
    assert reg.active.read_text() == "a"  # a new version does not take control by itself
    reg.activate(v2, "better")
    again = PolicyRegistry(tmp_path / "r")
    assert again.active.read_text() == "b"
    assert again.rollback() == "v0001" and again.active.read_text() == "a"
    assert (tmp_path / "r" / "v0002.pt").exists()


def test_worse_candidate_is_rejected_in_simulation(tmp_path: Path) -> None:
    """The trained single-intersection policy against one that always picks its worst phase."""
    good = Path("results/policies/single_ippo.pt")
    state = torch.load(good, map_location="cpu", weights_only=True)
    last = max(k for k in state["model"] if k.startswith("phase_head") and k.endswith("weight"))
    state["model"][last] = -state["model"][last]
    bad = tmp_path / "bad.pt"
    torch.save(state, bad)
    sc = ["configs/scenarios/single/single_normal.yaml"]
    spec = ContinualSpec(
        name="t",
        start=str(good),
        recent=sc,
        recent_seeds=[1],
        train=TrainSpec(name="x", env=EnvSpec(scenarios=sc), ppo=PPOSpec()),
        check=sc,
        check_seeds=3,
        workers=3,
    )
    learner = ContinualLearner(spec, root=tmp_path)
    before = learner.registry.active.read_bytes()
    out = learner.check_and_decide(bad)
    assert out["event"] == "reject" and out["difference"] > 0
    assert learner.registry.state["active"] == "v0001"
    assert learner.registry.active.read_bytes() == before
