from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
import torch

from atcs.config import EnvSpec, PPOSpec, SimSpec, ToySpec, TrainSpec
from atcs.rl.policy import OBS_KEYS, PhasePolicy, PolicyConfig, pad_batch, to_tensors
from atcs.rl.ppo import PPOTrainer, collect_episode, load_policy, scenario_for_episode
from atcs.rl.toy import HotPhaseToyEnv


def _toy_obs(n: int = 6) -> dict[str, torch.Tensor]:
    env = HotPhaseToyEnv(n_agents=n)
    obs, _ = env.reset(seed=1)
    return to_tensors([obs[a] for a in env.agents])


@pytest.mark.parametrize("value_norm", [False, True])
@pytest.mark.parametrize("variant", ["ippo", "mappo", "gat"])
def test_variants_solve_toy(variant: str, value_norm: bool, tmp_path: Path) -> None:
    spec = TrainSpec(
        name=f"toy_{variant}",
        variant=variant,  # type: ignore[arg-type]
        toy=ToySpec(n_agents=4, length=20),
        ppo=PPOSpec(lr=1e-3, minibatch=256, hidden=32, value_norm=value_norm),
        iterations=30,
        episodes_per_iter=4,
        workers=2,
        device="cpu",
    )
    hist = PPOTrainer(spec, root=tmp_path).train(log=False)
    assert np.mean([h["return_per_agent"] for h in hist[-5:]]) > 19
    pol = load_policy(tmp_path / spec.name / "checkpoints" / "last.pt")
    assert pol.cfg.variant == variant and pol.cfg.value_norm == value_norm


def test_gat_message_masks_missing_neighbours() -> None:
    torch.manual_seed(0)
    pol = PhasePolicy(PolicyConfig(hidden=16, variant="gat"))
    b = _toy_obs()
    emb = pol.embed(b)
    assert torch.equal(pol.message(b, emb), torch.zeros(6, 16))  # toy has no neighbours
    b["nbr"] = torch.randn_like(b["nbr"])
    b["nbr_mask"][:, :2] = 1.0
    m1 = pol.message(b, emb)
    b["nbr"][:, 5:] = 1000.0  # masked slots must not matter
    m2 = pol.message(b, emb)
    assert torch.allclose(m1, m2) and not torch.isnan(m1).any() and m1.abs().sum() > 0
    logits, values = pol(b)
    assert not torch.isnan(logits).any() and not torch.isnan(values).any()


def test_mappo_critic_uses_global_state_actor_does_not() -> None:
    torch.manual_seed(0)
    pol = PhasePolicy(PolicyConfig(hidden=16, variant="mappo"))
    b = _toy_obs()
    l1, v1 = pol(b)
    b["global"] = torch.randn_like(b["global"])
    l2, v2 = pol(b)
    assert torch.equal(l1, l2) and not torch.allclose(v1, v2)


def test_pad_batch_keeps_data_and_masks() -> None:
    small = {k: v.numpy() for k, v in _toy_obs(3).items()}
    big = {k: v.numpy() for k, v in _toy_obs(2).items()}
    big = {k: (np.pad(v, ((0, 0), (0, 4), (0, 0))) if k == "links" else v) for k, v in big.items()}
    big["link_mask"] = np.pad(big["link_mask"], ((0, 0), (0, 4)))
    big["phase_links"] = np.pad(big["phase_links"], ((0, 0), (0, 0), (0, 4)))
    for a in (small, big):
        a["action"] = np.zeros(len(a["links"]), int)
    out = pad_batch([small, big])
    assert out["links"].shape[1] == big["links"].shape[1]
    assert np.array_equal(out["links"][:3, : small["links"].shape[1]], small["links"])
    assert out["link_mask"][:3, small["links"].shape[1] :].sum() == 0
    assert set(OBS_KEYS) <= set(out)


def test_mixed_networks_episode(tmp_path: Path) -> None:
    spec = TrainSpec(
        name="mix",
        env=EnvSpec(
            scenarios=[
                "configs/scenarios/probe/grid2p_4500.yaml",
                "configs/scenarios/probe/grid4p_4500.yaml",
            ],
            sim=SimSpec(end_cap=1200),
            horizon=60.0,
        ),
        device="cpu",
    )
    picked = {scenario_for_episode(spec, s) for s in range(20)}
    assert len(picked) == 2
    pol = PhasePolicy(PolicyConfig(hidden=64))
    state = {k: v for k, v in pol.state_dict().items()}
    a = collect_episode((spec.model_dump_json(), state, 1, False))
    b = collect_episode((spec.model_dump_json(), state, 2, False))
    batch = pad_batch([a["arrays"], b["arrays"]])
    assert len(batch["action"]) == len(a["arrays"]["action"]) + len(b["arrays"]["action"])


def test_pilot_configs_train_on_full_synthetic_mix() -> None:
    import yaml

    from atcs.networks.mix_report import describe

    cfgs = [Path(f"configs/train/pilot_{v}.yaml") for v in ("ippo", "mappo", "gat")]
    specs = [yaml.safe_load(c.read_text(encoding="utf-8")) for c in cfgs]
    assert all(s["env"]["scenarios"] == specs[0]["env"]["scenarios"] for s in specs)
    assert [s["variant"] for s in specs] == ["ippo", "mappo", "gat"]
    assert len({s["seed"] for s in specs}) == 1 and specs[0]["ppo"].get("value_norm") is True
    rows = describe(cfgs[0])
    assert all(r["kind"] in ("grid", "irregular") and r["path"] is None for r in rows)
    grids = [set(r["phases"]) for r in rows if r["kind"] == "grid"]
    assert {2} in grids and {4} in grids
    irr = set().union(*(r["phases"] for r in rows if r["kind"] == "irregular"))
    assert min(irr) == 3 and max(irr) == 8
    assert not any("greater_noida" in sc for sc in specs[0]["env"]["scenarios"])
