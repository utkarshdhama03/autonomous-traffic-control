"""Signal link index <-> junction request index mapping, foes and derived phases."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

import libsumo
import pytest

from atcs import sumo_paths
from atcs.config import NetworkSpec
from atcs.networks.build import build_network
from atcs.signals.network_signals import load_network_signals

NETS = {
    "right": NetworkSpec(),
    "left": NetworkSpec(lefthand=True),
    "irregular": NetworkSpec(kind="irregular", rand_seed=3),
    "grid3lanes": NetworkSpec(rows=2, cols=3, lanes=3, block_length=150),
    "irregular_lh_incoming": NetworkSpec(
        kind="irregular", rand_seed=5, lefthand=True, tls_layout="incoming"
    ),
    # one signal controlling 6 junctions: signal index != request index for most links
    "joined": NetworkSpec(rows=2, cols=3, block_length=40, tls_join=True),
    # real map, left-hand traffic, joined dual-carriageway signals
    "greater_noida": NetworkSpec(
        kind="file", path="data/networks/greater_noida/signalized.net.xml"
    ),
}


def test_joined_network_has_differing_numberings() -> None:
    ns = load_network_signals(build_network(NETS["joined"]))
    differing = [
        ln for i in ns.tls.values() for ls in i.links for ln in ls if ln.index != ln.request_index
    ]
    assert len(differing) > 10


@pytest.fixture(scope="module", params=sorted(NETS))
def net(request: pytest.FixtureRequest) -> Path:
    return build_network(NETS[request.param])


def _int_lanes(net: Path) -> dict[str, list[str]]:
    root = ET.parse(net).getroot()
    return {
        j.get("id", ""): (j.get("intLanes") or "").split()
        for j in root.iter("junction")
        if j.get("type") == "traffic_light"
    }


def test_signal_index_matches_sumo_controlled_links(net: Path) -> None:
    ns = load_network_signals(net)
    libsumo.start([str(sumo_paths.binary("sumo")), "-n", str(net), "--no-step-log"])
    try:
        for tid, info in ns.tls.items():
            ctrl = libsumo.trafficlight.getControlledLinks(tid)
            assert len(ctrl) == info.n_links
            for i, entries in enumerate(ctrl):
                ours = {(ln.in_lane, ln.out_lane, ln.via) for ln in info.links[i]}
                sumo = {(a, b, v) for a, b, v in entries}
                assert ours == sumo, (tid, i)
    finally:
        libsumo.close()


def test_request_index_matches_internal_lane_order(net: Path) -> None:
    """A junction lists its internal lanes in request-index order; for a split internal path
    (internal junction) it lists the continuation lane. Our request index must point there."""
    ns = load_network_signals(net)
    int_lanes = _int_lanes(net)
    root = ET.parse(net).getroot()
    cont: dict[str, str] = {}  # internal lane -> next internal lane (via of internal connection)
    for c in root.iter("connection"):
        frm, via = c.get("from", ""), c.get("via")
        if frm.startswith(":") and via:
            cont[f"{frm}_{c.get('fromLane')}"] = via
    checked = 0
    for info in ns.tls.values():
        for links in info.links:
            for ln in links:
                assert ln.via is not None
                chain = [ln.via]
                while chain[-1] in cont and len(chain) < 5:
                    chain.append(cont[chain[-1]])
                listed = int_lanes[ln.junction][ln.request_index]
                assert listed in chain, (ln, listed, chain)
                checked += 1
    assert checked > 0


def test_hand_checked_foes_right_hand_grid() -> None:
    """Junction A1 of the 4x4 right-hand grid, checked by hand against the net file:
    link 3 = north approach left turn (A2A1_1 -> A1B1_1)
    link 9 = south approach through (A0A1_0 -> A1A2_0)
    link 1 = north approach through (A2A1_0 -> A1A0_0)
    link 0 = north approach right turn (A2A1_0 -> A1left1_0)"""
    info = load_network_signals(build_network(NETS["right"])).tls["A1"]
    assert info.links[3][0].in_lane == "A2A1_1" and info.links[3][0].out_lane == "A1B1_1"
    assert info.links[9][0].in_lane == "A0A1_0" and info.links[9][0].out_lane == "A1A2_0"
    assert info.foes[3, 9] and info.foes[9, 3]  # opposing left vs through conflict
    assert info.yields[3, 9] and not info.yields[9, 3]  # the left turn yields
    assert not info.foes[0, 1]  # same lane, diverging: no conflict
    assert not info.foes[1, 9]  # opposing throughs do not cross
    assert info.foes[1, 4] or info.foes[1, 5]  # north through vs east approach: conflict


def test_left_hand_left_turn_is_the_short_turn() -> None:
    ns = load_network_signals(build_network(NETS["left"]))
    assert ns.lefthand
    info = ns.tls["A1"]
    # In left-hand traffic the left turn is the near-side turn: it does not yield to the
    # opposing through traffic, but the right turn does.
    for links in info.links:
        ln = links[0]
        if ln.direction != "r":
            continue
        opposing = [
            j
            for j, other in enumerate(info.links)
            if other[0].direction == "s"
            and other[0].from_edge != ln.from_edge
            and info.foes[ln.index, j]
        ]
        assert opposing, "right turn in left-hand traffic must cross opposing through traffic"
        assert any(info.yields[ln.index, j] for j in opposing)


def test_derived_phases_have_no_protected_conflicts(net: Path) -> None:
    """Self-consistency: every green phase derived from SUMO's own programs passes the check."""
    ns = load_network_signals(net)
    assert ns.tls
    for info in ns.tls.values():
        assert info.n_phases >= 2
        for p in info.phases:
            assert len(p) == info.n_links
            assert set(p) <= set("Ggr")
            assert info.conflicts(p) == []
        # every link is served by some phase
        assert info.phase_links.any(axis=0).all()
