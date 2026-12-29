"""Property tests: random request streams never make the shield produce an unsafe trace."""

from __future__ import annotations

from functools import cache

import numpy as np
import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from atcs.config import NetworkSpec, ShieldSpec
from atcs.networks.build import build_network
from atcs.signals.invariants import check_trace
from atcs.signals.network_signals import NetworkSignals, TLSInfo, load_network_signals
from atcs.signals.shield import Shield, ShieldViolation, waiting_per_phase

NETS = {
    "right": NetworkSpec(),
    "left": NetworkSpec(lefthand=True),
    "irregular": NetworkSpec(kind="irregular", rand_seed=3),
    "irregular_lh_incoming": NetworkSpec(
        kind="irregular", rand_seed=5, lefthand=True, tls_layout="incoming"
    ),
    "joined": NetworkSpec(rows=2, cols=3, block_length=40, tls_join=True),
    # real map, left-hand traffic, joined dual-carriageway signals
    "greater_noida": NetworkSpec(
        kind="file", path="data/networks/greater_noida/signalized.net.xml"
    ),
}


@cache
def signals(name: str) -> NetworkSignals:
    return load_network_signals(build_network(NETS[name]))


def _drive(
    info: TLSInfo, spec: ShieldSpec, requests: list[int | None], waiting: list[list[int]]
) -> tuple[list[str], list[bool]]:
    sh = Shield(info, spec)
    states, others = [], []
    for t, (req, w) in enumerate(zip(requests, waiting, strict=True)):
        link_wait = np.array(w[: info.n_links], dtype=float)
        wpp = waiting_per_phase(info, link_wait, sh.phase)
        others.append(any(wpp[q] > 0 for q in range(info.n_phases) if q != sh.phase))
        states.append(sh.step(float(t), req, wpp))
    return states, others


@st.composite
def scenario(draw: st.DrawFn, name: str) -> tuple[TLSInfo, ShieldSpec, list, list]:
    ns = signals(name)
    tid = draw(st.sampled_from(ns.ids))
    info = ns.tls[tid]
    spec = ShieldSpec(
        yellow=draw(st.sampled_from([3.0, 4.0, 1.0])),
        all_red=draw(st.sampled_from([2.0, 1.0, 0.0])),
        min_green=draw(st.sampled_from([10.0, 5.0, 1.0])),
        max_green=draw(st.sampled_from([60.0, 30.0, 15.0])),
    )
    n = draw(st.integers(100, 400))
    # sticky random requests: segments of a repeated request (None = no opinion)
    requests: list[int | None] = []
    while len(requests) < n:
        r = draw(st.one_of(st.none(), st.integers(0, info.n_phases - 1)))
        requests += [r] * draw(st.integers(1, 30))
    requests = requests[:n]
    p_wait = draw(st.sampled_from([0.0, 0.2, 0.8]))
    seed = draw(st.integers(0, 2**31 - 1))
    rng = np.random.default_rng(seed)
    waiting = (rng.random((n, info.n_links)) < p_wait).astype(int).tolist()
    return info, spec, requests, waiting


@pytest.mark.parametrize("name", sorted(NETS))
def test_random_requests_never_violate(name: str) -> None:
    @settings(
        max_examples=60,
        deadline=None,
        suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large],
    )
    @given(scenario(name))
    def run(case: tuple[TLSInfo, ShieldSpec, list, list]) -> None:
        info, spec, requests, waiting = case
        states, others = _drive(info, spec, requests, waiting)
        assert check_trace(info, spec, states, others) == []

    run()


def test_shield_obeys_requests_eventually() -> None:
    info = signals("right").tls["B1"]
    spec = ShieldSpec()
    states, _ = _drive(info, spec, [1] * 30, [[0] * info.n_links] * 30)
    # min green 10 s from t=0, then 3 s yellow + 2 s all-red: phase 1 shown from t=15
    assert states[9] == info.phases[0]
    assert "y" in states[10] and "y" in states[12] and "y" not in states[13]
    assert set(states[13]) <= {"r"} and set(states[14]) <= {"r"}
    assert states[15] == info.phases[1]


def test_max_green_forces_switch_when_others_wait() -> None:
    info = signals("right").tls["B1"]
    spec = ShieldSpec(max_green=20)
    waiting = [[1] * info.n_links] * 60
    states, _ = _drive(info, spec, [0] * 60, waiting)  # controller insists on phase 0
    assert states[19] == info.phases[0]
    assert "y" in states[20]


def test_invalid_request_rejected() -> None:
    info = signals("right").tls["B1"]
    sh = Shield(info, ShieldSpec())
    with pytest.raises(ValueError):
        sh.step(0.0, info.n_phases, [0.0] * info.n_phases)


# ------------------------------------------------------------- the checker must catch bad traces
def _good(info: TLSInfo) -> list[str]:
    states, _ = _drive(info, ShieldSpec(), [1] * 40, [[0] * info.n_links] * 40)
    return states


def test_checker_catches_green_to_red() -> None:
    info = signals("right").tls["B1"]
    bad = [info.phases[0]] * 12 + ["r" * info.n_links] * 3 + [info.phases[1]] * 12
    assert any("without yellow" in m for m in check_trace(info, ShieldSpec(), bad))


def test_checker_catches_short_yellow_and_clearance() -> None:
    info = signals("right").tls["B1"]
    y = "".join("y" if c in "Gg" else "r" for c in info.phases[0])
    bad = [info.phases[0]] * 12 + [y] * 1 + [info.phases[1]] * 12
    msgs = check_trace(info, ShieldSpec(), bad)
    assert any("yellow lasted" in m for m in msgs)
    assert any("after a yellow" in m for m in msgs)


def test_checker_catches_short_green_and_conflict() -> None:
    info = signals("right").tls["B1"]
    good = _good(info)
    assert check_trace(info, ShieldSpec(), good) == []
    assert any("lasted" in m for m in check_trace(info, ShieldSpec(min_green=20), good))
    all_g = "G" * info.n_links
    with pytest.raises(ShieldViolation):
        bad_info = info
        sh = Shield(bad_info, ShieldSpec())
        sh.info.phases[0], saved = all_g, sh.info.phases[0]
        try:
            sh.step(0.0, 0, [0.0] * info.n_phases)
        finally:
            sh.info.phases[0] = saved
    assert any("conflicting" in m for m in check_trace(info, ShieldSpec(), [all_g] * 3))


def test_checker_catches_max_green_overrun() -> None:
    info = signals("right").tls["B1"]
    trace = [info.phases[0]] * 80
    assert any("beyond max" in m for m in check_trace(info, ShieldSpec(), trace, [True] * 80))
    assert not check_trace(info, ShieldSpec(), trace, [False] * 80)
