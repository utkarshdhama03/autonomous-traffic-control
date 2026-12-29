from atcs.config import load_scenario
from atcs.evaluation import gn_load_check as lc


def test_rule() -> None:
    assert lc.too_heavy({"a": 3, "b": 5}, 5)
    assert not lc.too_heavy({"a": 2, "b": 5}, 5)
    assert lc.comparable({"a": 0, "b": 5})
    assert not lc.comparable({"a": 1, "b": 5})


def test_only_baselines_and_validation_seeds() -> None:
    spec = lc.baseline_spec()
    assert [c.name for c in spec.controllers] == [
        "fixed_time",
        "actuated",
        "max_pressure",
        "max_pressure_space",
    ]
    assert spec.split == "validation"


def test_scaling_never_goes_below_the_normal_level() -> None:
    d = "configs/scenarios/greater_noida/"
    base = load_scenario(d + "normal_signalized.yaml").demand
    high = lc.scaled(load_scenario(d + "high_signalized.yaml"), "high", 1.2).demand
    assert high.rate_veh_per_hour == base.rate_veh_per_hour * 1.2
    surge = lc.scaled(load_scenario(d + "surge_signalized.yaml"), "surge", 1.4).demand
    assert surge.rate_veh_per_hour == base.rate_veh_per_hour
    assert {m for _, m in surge.profile} == {1.0, 1.4}


def test_scales_down_step_by_step_until_a_baseline_finishes(monkeypatch) -> None:
    seen = []

    def fake(spec, scenarios, factors):
        seen.append(dict(factors))
        return [
            {"level": lv, "factor": f, "controller": c, "gridlock": lv == "high" and f > 1.3}
            for lv, f in factors.items()
            for c in ("a", "b")
            for _ in range(lc.N_SEEDS)
        ]

    monkeypatch.setattr(lc, "_run", fake)
    _, verdict = lc.choose(lc.baseline_spec())
    assert seen == [{"high": 1.5, "surge": 2.0}, {"high": 1.4}, {"high": 1.3}]
    assert verdict["high"] == {"too_heavy": True, "factor": 1.3, "comparable": True}
    assert verdict["surge"] == {"too_heavy": False, "factor": 2.0, "comparable": None}
