"""Detectors must cover 100 m before every stop line, or the whole approach road if it is shorter.
Before the fix they saw only the last 0.2-5 m where a turn lane cuts the road before the signal."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import pytest
import sumolib

from atcs.config import ShieldSpec, SimSpec, load_scenario
from atcs.controllers.baselines import FixedTimeController
from atcs.evaluation.episode import prepare
from atcs.networks.build import build_network
from atcs.signals.layer import SignalLayer
from atcs.signals.network_signals import load_network_signals
from atcs.sim.runner import SimRunner

RANGE = SimSpec().detector_range
NETWORKS = [  # every network with signals that is trained, tuned, tested or shown
    "single/single_normal",
    "single/single4p_high",
    "train/grid2p_normal",
    "train/grid4p_normal",
    "train/irr40_normal",
    "train/irr43lh_normal",
    "train/irr45lh_normal",
    "heldout/grid6x6_normal",
    "greater_noida/normal_signalized",
]


def approach_road(net: sumolib.net.Net, edge_id: str) -> float:
    """Length of the road up to the stop line, back to the last junction where roads meet or a
    signal stands. Written independently of the detector code."""
    signals = {n.getID() for n in net.getNodes() if n.getType().startswith("traffic_light")}
    edge, total = net.getEdge(edge_id), 0.0
    while True:
        total += edge.getLength()
        node = edge.getFromNode()
        if len(node.getIncoming()) != 1 or node.getID() in signals or total > 1000:
            return total
        before = node.getIncoming()[0]
        if edge not in before.getOutgoing():  # dead end: only the other side of the same road
            return total
        edge = before


@pytest.mark.parametrize("name", [*NETWORKS, "heldout/irr46_normal"])
def test_every_approach_is_covered(name: str) -> None:
    path = build_network(load_scenario(f"configs/scenarios/{name}.yaml").network)
    ns, net = load_network_signals(path), sumolib.net.readNet(str(path))
    short = {}
    for info in ns.tls.values():
        for lane in info.in_lanes():
            # pieces from the stop line backwards must join up without a hole
            covered = ns.lane_length[lane]
            for _, start, length in sorted(ns.upstream.get(lane, []), key=lambda x: x[1]):
                if start <= covered + 0.01:
                    covered = max(covered, start + length)
            need = min(RANGE, approach_road(net, lane.rsplit("_", 1)[0]))
            inside = any(ln.startswith(":") for ln, _, _ in ns.upstream.get(lane, []))
            # a road too short for a vehicle: the queue stands in the junction before it
            if covered < need - 0.01 or (need < 7.5 and not inside):
                short[lane] = (covered, need)
    assert not short


@pytest.mark.parametrize("name", NETWORKS)
def test_detectors_count_every_vehicle_in_the_zone(name: str, tmp_path: Path) -> None:
    sc = load_scenario(f"configs/scenarios/{name}.yaml")
    net, demand = prepare(sc, 0, tmp_path)
    runner = SimRunner(net, demand, SimSpec(), 0, tmp_path, demand_duration=sc.demand.duration)
    layer = SignalLayer(FixedTimeController(default_green=30.0), SimSpec(), ShieldSpec(), 0)
    runner.start()
    seen: Counter[str] = Counter()
    want: Counter[str] = Counter()
    try:
        layer.on_start(runner)
        b = layer.obs_builder
        road_of = {
            (tid, i): links[0].from_edge
            for tid, info in layer.ns.tls.items()
            for i, links in enumerate(info.links)
            if links
        }
        zone = {ln for segs in layer.ns.upstream.values() for ln, _, _ in segs} | b.in_set
        while runner.time < 700:
            layer.on_step(runner)
            if runner.time > 300 and runner.time % 20 == 0:
                for ln in b.in_lanes:
                    seen[ln.rsplit("_", 1)[0]] += b.halting.get(ln, 0) + b.moving.get(ln, 0)
                # SUMO's own answer: distance to the next stop line along the vehicle's route
                for v in runner.conn.vehicle.getIDList():
                    nxt = runner.conn.vehicle.getNextTLS(v)
                    if nxt and nxt[0][2] <= RANGE and runner.conn.vehicle.getLaneID(v) in zone:
                        want[road_of[nxt[0][0], nxt[0][1]]] += 1
            runner.step()
    finally:
        runner.close()
    assert sum(want.values()) > 50
    assert sum(seen.values()) == pytest.approx(sum(want.values()), rel=0.005)
    assert not {r: (seen[r], n) for r, n in want.items() if abs(seen[r] - n) > 2}
