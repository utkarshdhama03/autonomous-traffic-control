from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
import torch

from atcs.config import EnvSpec, NetworkSpec, ScenarioSpec, SimSpec
from atcs.controllers.learned import LearnedController
from atcs.env.traffic_env import TrafficSignalEnv
from atcs.evaluation.episode import run_episode
from atcs.forecast.experiment import SEEDS, windows
from atcs.forecast.model import ForecastGRU, LiveForecaster, load_model, save_model
from atcs.forecast.roads import HORIZONS, N_FEATURES, WINDOW, RoadMap, RoadRecorder
from atcs.networks.build import build_network
from atcs.rl.policy import PhasePolicy, PolicyConfig
from atcs.seeds import split_of
from atcs.signals.layer import SignalLayer


@pytest.fixture(scope="module")
def road() -> RoadMap:
    return RoadMap(build_network(NetworkSpec(rows=2, cols=2)))


def test_windows_align_inputs_and_targets(road: RoadMap) -> None:
    t, e = 40, len(road.ids)
    minutes = np.zeros((t, e, 3), np.float32)
    minutes[..., 0] = np.arange(t)[:, None] + np.arange(e)[None] / 1000  # value names its cell
    x, y, last = windows(road, minutes)
    assert x.shape == (len(last) * e, WINDOW, N_FEATURES) and list(last) == list(range(9, 25))
    k = 3 * e + 5  # fourth window, road 5
    assert np.allclose(x[k, :, 0], minutes[3:13, 5, 0])
    assert np.allclose(y[k], [minutes[12 + h, 5, 0] for h in HORIZONS])


def test_untrained_model_is_persistence() -> None:
    x = torch.rand(7, WINDOW, N_FEATURES)
    assert torch.allclose(ForecastGRU()(x), x[:, -1, :1].expand(-1, 3))


def test_splits_do_not_overlap() -> None:
    for name, seeds in SEEDS.items():
        assert {split_of(s) for s in seeds} == {name}


def test_recorder_measures_fill(road: RoadMap) -> None:
    class Edge:
        def getLastStepVehicleNumber(self, e: str) -> int:
            return 4 if e == road.ids[0] else 0

        def getLastStepHaltingNumber(self, e: str) -> int:
            return 1

        def getLastStepMeanSpeed(self, e: str) -> float:
            return float(road.speed[0]) / 2

    class Conn:
        edge = Edge()

    rec = RoadRecorder(road)
    done = [rec.step(Conn(), float(t)) for t in range(1, 121)]
    assert sum(done) == 2 and done[59] and done[119]
    assert np.allclose(rec.minutes[0][0], [4 / road.capacity[0], 0.25, 0.5])
    assert np.allclose(rec.minutes[0][1], [0, 0, 1])


def test_forecast_reaches_policy_in_training_and_in_evaluation(
    small_scenario: ScenarioSpec, tmp_path: Path
) -> None:
    fc = tmp_path / "f.pt"
    save_model(ForecastGRU(), fc, {})
    assert load_model(fc).hidden == 48
    env = TrafficSignalEnv(EnvSpec(forecast=str(fc), horizon=900), scenario=small_scenario)
    obs, _ = env.reset(seed=1)
    assert next(iter(obs.values()))["links"].shape[1] == 7
    seen = 0.0
    while env.agents:
        obs, *_ = env.step({a: 0 for a in env.agents})
        seen = max(seen, max(float(o["links"][:, 5:].max()) for o in obs.values()))
    assert seen > 0
    policy = PhasePolicy(PolicyConfig(link_dim=7, forecast=str(fc)))
    ck = tmp_path / "p.pt"
    torch.save({"model": policy.state_dict(), "policy_config": policy.config_dict()}, ck)
    layer = SignalLayer(LearnedController(ck), SimSpec(), EnvSpec().shield, 1)
    res = run_episode(small_scenario, 1, SimSpec(), tmp_path / "w", hook=layer)
    assert isinstance(layer.forecaster, LiveForecaster) and layer.forecaster.forecast is not None
    assert res.summary["n_unfinished"] == 0
