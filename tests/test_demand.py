from __future__ import annotations

from collections import Counter

import numpy as np
import sumolib

from atcs.config import DemandSpec, NetworkSpec, ODWindow
from atcs.networks.build import build_network
from atcs.scenarios.demand import find_terminals, generate_trips


def _terms():  # type: ignore[no-untyped-def]
    net = sumolib.net.readNet(str(build_network(NetworkSpec())))
    return net, find_terminals(net)


def test_trips_seeded_and_rate_close() -> None:
    _, terms = _terms()
    spec = DemandSpec(rate_veh_per_hour=3000)
    a = generate_trips(spec, terms, np.random.default_rng(1))
    b = generate_trips(spec, terms, np.random.default_rng(1))
    c = generate_trips(spec, terms, np.random.default_rng(2))
    assert a == b and a != c
    assert 2800 < len(a) < 3200  # Poisson(3000): +-3.6 sigma
    assert all(0 <= t.depart < 3600 for t in a)
    assert set(Counter(t.vtype for t in a)) == {"car", "motorcycle", "bus", "truck"}


def test_no_trip_exits_where_it_entered() -> None:
    net, terms = _terms()
    for t in generate_trips(DemandSpec(), terms, np.random.default_rng(3)):
        o = net.getEdge(t.origin).getFromNode().getID()
        d = net.getEdge(t.destination).getToNode().getID()
        assert o != d


def test_directional_window_biases_origins() -> None:
    _, terms = _terms()
    side = {e: s for e, s, _ in terms.origins}
    spec = DemandSpec(od_windows=[ODWindow(origin={"W": 1.0}, destination={"E": 1.0})])
    trips = generate_trips(spec, terms, np.random.default_rng(4))
    assert {side[t.origin] for t in trips} == {"W"}


def test_emergency_vehicles_added() -> None:
    _, terms = _terms()
    trips = generate_trips(DemandSpec(), terms, np.random.default_rng(5), emergency_per_hour=20)
    assert 5 < sum(t.vtype == "emergency" for t in trips) < 40


def test_grid_entries_reach_every_exit() -> None:
    """On grids every entry reaches every exit, so reachability filtering changes no draws."""
    _, terms = _terms()
    exits = {d[0] for d in terms.destinations}
    assert all(terms.reach[o] == exits for o, _, _ in terms.origins)


def test_interior_edges_unchanged_on_two_phase_grid_and_exist_with_turn_lanes() -> None:
    from atcs.config import NetworkSpec as NS

    net = sumolib.net.readNet(str(build_network(NS())))
    terms = find_terminals(net)
    both_signal = sorted(
        e.getID()
        for e in net.getEdges()
        if e.getFromNode().getType() == "traffic_light"
        and e.getToNode().getType() == "traffic_light"
    )
    assert terms.interior_edges == both_signal  # same choice as before turn lanes existed
    net4 = sumolib.net.readNet(str(build_network(NS(turn_lanes=1))))
    assert any(net4.getEdge(e).getLaneNumber() >= 2 for e in find_terminals(net4).interior_edges)
