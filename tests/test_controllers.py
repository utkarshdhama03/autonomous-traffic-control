from __future__ import annotations

import numpy as np

from atcs.config import NetworkSpec, ShieldSpec
from atcs.controllers.baselines import (
    ActuatedController,
    FixedTimeController,
    MaxPressureController,
)
from atcs.evaluation.webster import webster_greens
from atcs.networks.build import build_network
from atcs.signals.network_signals import load_network_signals
from atcs.signals.observation import IntersectionObs


def _info():  # type: ignore[no-untyped-def]
    return load_network_signals(build_network(NetworkSpec())).tls["B1"]


def _obs(info, phase: int = 0, tip: float = 20.0, **arrays: np.ndarray) -> IntersectionObs:  # type: ignore[no-untyped-def]
    n = info.n_links
    z = np.zeros(n)
    lanes: dict[str, int] = {}
    idx = np.array([lanes.setdefault(ls[0].in_lane, len(lanes)) for ls in info.links])
    return IntersectionObs(
        tls=info.id,
        queue=arrays.get("queue", z),
        approach=arrays.get("approach", z),
        in_cap=np.full(n, 13.3),
        first_wait=z,
        out_count=arrays.get("out_count", z),
        out_cap=np.full(n, 13.3),
        green=info.phase_links[phase],
        phase=phase,
        in_transition=False,
        time_in_phase=tip,
        phase_links=info.phase_links,
        in_lane_idx=idx,
        out_queue=arrays.get("out_queue", z),
    )


def test_max_pressure_picks_highest_pressure_phase() -> None:
    info = _info()
    q = np.where(info.phase_links[1], 5.0, 0.0)
    mp = MaxPressureController()
    assert mp._decide(_obs(info, 0, queue=q)) == 1
    assert mp._decide(_obs(info, 1, queue=q)) == 1
    # margin: small advantage is not enough to switch
    q_small = np.where(info.phase_links[1] & ~info.phase_links[0], 0.1, 0.0)
    assert MaxPressureController(margin=2)._decide(_obs(info, 0, queue=q_small)) == 0


def test_space_check_ignores_blocked_downstream() -> None:
    info = _info()
    q = np.where(info.phase_links[1], 5.0, 0.0) + np.where(info.phase_links[0], 2.0, 0.0)
    full = np.where(info.phase_links[1], 13.3, 0.0)  # phase 1's exits are full
    o = _obs(info, 0, queue=q, out_count=full)
    assert MaxPressureController()._decide(_obs(info, 0, queue=q)) == 1
    assert MaxPressureController(space_threshold=0.8)._decide(o) == 0


def test_actuated_gap_out_and_max_out() -> None:
    info = _info()
    act = ActuatedController(max_out=40, gap_vehicles=0)
    other = np.where(info.phase_links[1] & ~info.phase_links[0], 3.0, 0.0)
    cur = np.where(info.phase_links[0], 2.0, 0.0)
    # vehicles still arriving on the green approach: extend
    assert act._decide(_obs(info, 0, tip=20, queue=other, approach=cur)) == 0
    # gap out: nothing approaching on green, demand elsewhere
    assert act._decide(_obs(info, 0, tip=20, queue=other)) == 1
    # max out
    assert act._decide(_obs(info, 0, tip=40, queue=other, approach=cur)) == 1
    # no demand elsewhere: stay
    assert act._decide(_obs(info, 0, tip=40)) == 0
    # never before min green
    assert act._decide(_obs(info, 0, tip=5, queue=other)) == 0


def test_fixed_time_cycles_on_plan() -> None:
    info = _info()
    ft = FixedTimeController()
    ft.greens = {info.id: [15.0, 25.0]}
    assert ft.act({info.id: _obs(info, 0, tip=10)}, 0)[info.id] == 0
    assert ft.act({info.id: _obs(info, 0, tip=15)}, 0)[info.id] == 1
    assert ft.act({info.id: _obs(info, 1, tip=20)}, 0)[info.id] == 1
    assert ft.act({info.id: _obs(info, 1, tip=25)}, 0)[info.id] == 0


def test_webster_greens() -> None:
    info = _info()
    sh = ShieldSpec()
    # put heavy flow on phase 0 movements only
    flows: dict[tuple[str, str], float] = {}
    for i, links in enumerate(info.links):
        ln = links[0]
        if info.phase_links[0, i]:
            flows[(ln.from_edge, ln.to_edge)] = 400.0
        else:
            flows[(ln.from_edge, ln.to_edge)] = 100.0
    g, d = webster_greens(info, flows, sh, 1.0)
    assert d["lost"] == 2 * (sh.yellow + sh.all_red)
    assert 0 < d["Y"] < 1
    expected_c0 = (1.5 * d["lost"] + 5) / (1 - d["Y"])
    assert abs(d["C0"] - expected_c0) < 1e-9
    assert g[0] > g[1]
    assert all(x % 5 == 0 and sh.min_green <= x <= sh.max_green for x in g)
    # saturated: cycle capped, greens clamped to max green
    big = {k: 5000.0 for k in flows}
    g2, d2 = webster_greens(info, big, sh, 1.0)
    assert d2["cycle"] == 180.0 and max(g2) <= sh.max_green


def test_tuned_fixed_time_plans_found_next_to_tuned_file(tmp_path) -> None:  # type: ignore[no-untyped-def]
    import json

    import yaml

    from atcs.controllers.baselines import make_controller

    tuned = tmp_path / "t" / "tuned.yaml"
    tuned.parent.mkdir()
    # stored plans_dir is a foreign, non-existent path: must be ignored
    best = {"fixed_time": {"plans_dir": "C:\\elsewhere\tuning", "cycle_multiplier": 2.0}}
    tuned.write_text(yaml.safe_dump({"best": best}), encoding="utf-8")
    plans = {"2": {"B1": [20.0, 30.0]}}
    (tuned.parent / "webster_s.json").write_text(json.dumps({"plans": plans}), encoding="utf-8")
    ctrl = make_controller("fixed_time", {"tuned": str(tuned)}, "s")
    assert isinstance(ctrl, FixedTimeController)
    assert ctrl.plans == {"B1": [20.0, 30.0]}


def test_max_pressure_ignores_moving_downstream_vehicles() -> None:
    """Vehicles just released onto the outgoing lane (moving, counted in out_count) must not
    reduce the pressure of the phase that released them; a downstream queue must."""
    info = _info()
    q = np.where(info.phase_links[0], 3.0, 0.0) + np.where(info.phase_links[1], 2.0, 0.0)
    moving_out = np.where(info.phase_links[0], 10.0, 0.0)
    for space in (None, 0.8):  # both max-pressure versions share the formula
        mp = MaxPressureController(space_threshold=space)
        assert mp._decide(_obs(info, 0, queue=q, out_count=moving_out)) == 0
        assert mp._decide(_obs(info, 0, queue=q, out_queue=moving_out)) == 1
    # the old formula leaves the phase it has just served: this test would have caught the bug
    old = MaxPressureController(downstream="first_stretch")
    assert old._decide(_obs(info, 0, queue=q, out_count=moving_out)) == 1
