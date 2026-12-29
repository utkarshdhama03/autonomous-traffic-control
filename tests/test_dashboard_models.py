from __future__ import annotations

from pathlib import Path

import pytest
import torch
import yaml

from atcs.api import catalog
from atcs.api.worker import LiveRun
from atcs.forecast.model import ForecastGRU, save_model
from atcs.rl.policy import PhasePolicy, PolicyConfig


def test_models_appear_only_when_their_file_exists(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fc, ck = tmp_path / "f.pt", tmp_path / "p.pt"
    cfg = tmp_path / "models.yaml"
    cfg.write_text(
        yaml.safe_dump(
            {
                "forecaster": str(fc),
                "policies": {"ippo": {"label": "Learned: IPPO", "checkpoint": str(ck)}},
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(catalog, "MODELS", cfg)
    assert catalog.forecaster() is None and "ippo" not in catalog.controllers()
    save_model(ForecastGRU(), fc, {})
    policy = PhasePolicy(PolicyConfig())
    torch.save({"model": policy.state_dict(), "policy_config": policy.config_dict()}, ck)
    assert catalog.controllers()["ippo"] == "Learned: IPPO"

    sid = "single/single_normal"
    run = LiveRun(sid, "ippo", 0)
    try:
        for _ in range(601):
            run.step()
        view = run.view()
    finally:
        run.close()
    f = view["forecast"]
    n = len(catalog.network(sid)["edges"])
    assert len(f["now"]) == n and [len(a) for a in f["ahead"]] == [n] * 3
    assert f["ahead"][0] == f["now"]  # an untrained model is the persistence forecast
    assert max(f["now"]) > 0
    assert run.layer is not None and run.layer.controller.name == "ppo"
