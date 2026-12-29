from __future__ import annotations

import shutil
from pathlib import Path

import numpy as np
import pytest
import torch

from atcs.config import PPOSpec, ToySpec, TrainSpec
from atcs.rl.ppo import PPOTrainer, gae


def test_gae_bootstraps_only_on_truncation() -> None:
    r = np.array([1.0, 1.0])
    v = np.array([0.5, 0.5])
    g = 0.9
    # lam = 1: advantage = discounted return (+ bootstrap) - value
    term = gae(r, v, 0.0, g, 1.0)
    trunc = gae(r, v, 10.0, g, 1.0)
    assert np.allclose(term, [1 + g * 1 - 0.5, 1 - 0.5])
    assert np.allclose(trunc, [1 + g * 1 + g * g * 10 - 0.5, 1 + g * 10 - 0.5])
    # lam = 0: one-step TD errors
    assert np.allclose(gae(r, v, 10.0, g, 0.0), [1 + g * 0.5 - 0.5, 1 + g * 10 - 0.5])


def _spec(name: str, iterations: int, value_norm: bool = False) -> TrainSpec:
    return TrainSpec(
        name=name,
        toy=ToySpec(n_agents=4, length=20),
        ppo=PPOSpec(lr=1e-3, minibatch=256, hidden=32, value_norm=value_norm),
        iterations=iterations,
        episodes_per_iter=4,
        workers=2,
        checkpoint_every=5,
    )


def test_ppo_solves_toy(tmp_path: Path) -> None:
    hist = PPOTrainer(_spec("toy", 30), root=tmp_path).train(log=False)
    first = hist[0]["return_per_agent"]
    last = np.mean([h["return_per_agent"] for h in hist[-5:]])
    assert first < 12  # random play: about 20 / mean(n_phases)
    assert last > 19  # optimum is 20 (one point per step)


def test_ppo_value_norm_solves_toy(tmp_path: Path) -> None:
    tr = PPOTrainer(_spec("toy_vn", 30, value_norm=True), root=tmp_path)
    hist = tr.train(log=False)
    assert np.mean([h["return_per_agent"] for h in hist[-5:]]) > 19
    mean, std = tr.policy.value_scale()
    assert float(tr.policy.ret_count) > 0 and float(mean) > 1 and float(std) > 0


def test_value_stats_match_numpy() -> None:
    from atcs.rl.policy import PhasePolicy, PolicyConfig

    pol = PhasePolicy(PolicyConfig(hidden=16, value_norm=True))
    rng = np.random.default_rng(0)
    parts = [rng.normal(5, 3, n) for n in (10, 1, 300)]
    for x in parts:
        pol.update_value_stats(torch.as_tensor(x, dtype=torch.float32))
    allx = np.concatenate(parts)
    assert np.isclose(float(pol.ret_mean), allx.mean(), atol=1e-4)
    assert np.isclose(float(pol.ret_var), allx.var(), rtol=1e-4)
    assert float(pol.ret_count) == len(allx)
    # disabled: no buffers, identity scale
    plain = PhasePolicy(PolicyConfig(hidden=16))
    assert "ret_mean" not in plain.state_dict()
    m, s = plain.value_scale()
    assert float(m) == 0 and float(s) == 1


@pytest.mark.parametrize("value_norm", [False, True])
def test_resume_continues_exactly(tmp_path: Path, value_norm: bool) -> None:
    a = PPOTrainer(_spec("run", 6, value_norm), root=tmp_path / "a")
    a.train(log=False)
    b = PPOTrainer(_spec("run", 6, value_norm), root=tmp_path / "b")
    b.train(max_iterations=3, log=False)
    assert b.iteration == 3
    first = torch.load(tmp_path / "b" / "run" / "checkpoints" / "iter_0000.pt", weights_only=True)
    assert first["iteration"] == 0  # untrained reference policy
    if value_norm:
        saved = torch.load(tmp_path / "b" / "run" / "checkpoints" / "last.pt", weights_only=True)
        assert float(saved["model"]["ret_count"]) > 0  # statistics are in the checkpoint
    # a fresh trainer object (new process state) resumes from the checkpoint
    b2 = PPOTrainer(_spec("run", 6, value_norm), root=tmp_path / "b")
    b2.train(log=False)
    assert b2.iteration == 6
    for (ka, va), (kb, vb) in zip(
        a.policy.state_dict().items(), b2.policy.state_dict().items(), strict=True
    ):
        assert ka == kb and torch.equal(va, vb), ka
    assert [h["iteration"] for h in b2.history] == list(range(1, 7))
    shutil.rmtree(tmp_path, ignore_errors=True)


def test_resume_allows_a_longer_run_but_nothing_else(tmp_path: Path) -> None:
    PPOTrainer(_spec("run", 1), root=tmp_path).train(log=False)
    longer = PPOTrainer(_spec("run", 2), root=tmp_path)
    longer.train(log=False)
    assert longer.iteration == 2
    other = _spec("run", 2).model_copy(update={"seed": 1})
    with pytest.raises(ValueError):
        PPOTrainer(other, root=tmp_path).train(log=False)


def test_training_seeds_never_share_traffic(tmp_path: Path) -> None:
    seen: list[set[int]] = []
    for seed in range(4):
        spec = _spec(f"s{seed}", 1).model_copy(update={"seed": seed})
        tr = PPOTrainer(spec, root=tmp_path)
        seen.append({s for i in range(700) for s in tr.episode_seeds(i)})
    assert all(max(s) < 10_000 for s in seen)
    assert sum(map(len, seen)) == len(set().union(*seen))
    assert min(seen[0]) == 0
