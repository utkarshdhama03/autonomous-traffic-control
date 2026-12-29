from __future__ import annotations

from atcs.config import NetworkSpec
from atcs.networks.build import build_network
from atcs.signals.network_signals import load_network_signals
from atcs.signals.priority import EmergencyPriority


class _FakeVehicle:
    def __init__(self, nxt: dict[str, list[tuple[str, int, float, str]]], speed: float) -> None:
        self.nxt, self.speed = nxt, speed

    def getNextTLS(self, vid: str) -> list[tuple[str, int, float, str]]:
        return self.nxt[vid]

    def getSpeed(self, vid: str) -> float:
        return self.speed


class _FakeConn:
    def __init__(self, vehicle: _FakeVehicle) -> None:
        self.vehicle = vehicle


def test_phase_serves_link_and_nearest_wins() -> None:
    ns = load_network_signals(
        build_network(NetworkSpec(kind="irregular", rand_seed=5, tls_layout="incoming"))
    )
    tid = next(t for t in ns.ids if ns.tls[t].n_phases >= 3)
    info = ns.tls[tid]
    ep = EmergencyPriority(ns, range_m=200)
    for link in range(info.n_links):
        q = ep.phase_for(tid, link, current=0)
        assert info.phase_links[q, link]
    # two vehicles: the nearer one (in time) decides
    a = next(i for i in range(info.n_links) if not info.phase_links[0, i])
    b = next(i for i in range(info.n_links) if info.phase_links[0, i])
    ep.vehicles = {"ev_far", "ev_near"}
    conn = _FakeConn(
        _FakeVehicle(
            {"ev_far": [(tid, b, 150.0, "r")], "ev_near": [(tid, a, 40.0, "r")]}, speed=10.0
        )
    )
    req = ep.requests(conn, {t: 0 for t in ns.ids})
    assert info.phase_links[req[tid], a]
    # out of range: no request
    ep.vehicles = {"ev_far"}
    conn = _FakeConn(_FakeVehicle({"ev_far": [(tid, a, 500.0, "r")]}, speed=10.0))
    assert ep.requests(conn, {t: 0 for t in ns.ids}) == {}
    # switched off for the ablation
    ep.enabled = False
    ep.vehicles = {"ev_near"}
    assert ep.requests(conn, {t: 0 for t in ns.ids}) == {}
