"""The committed Greater Noida networks reproduce from the committed OSM extract and route."""

from __future__ import annotations

from pathlib import Path

from atcs.networks.osm import GN_DIR, build_greater_noida, greater_noida_check
from atcs.signals.network_signals import load_network_signals

CONFIG = Path("configs/networks/greater_noida.yaml")


def _signature(net: Path) -> dict[str, tuple[int, int, int]]:
    ns = load_network_signals(net)
    return {tid: (i.n_links, i.n_phases, len(i.junctions)) for tid, i in ns.tls.items()}


def test_rebuild_matches_committed_networks(tmp_path: Path) -> None:
    build_greater_noida(CONFIG, out_dir=tmp_path)
    assert _signature(tmp_path / "signalized.net.xml") == _signature(GN_DIR / "signalized.net.xml")
    assert _signature(tmp_path / "current.net.xml") == {}  # no signals in "current"
    for v in ("current", "signalized"):
        a = (tmp_path / f"{v}.net.xml").read_text(encoding="utf-8").count("<edge ")
        b = (GN_DIR / f"{v}.net.xml").read_text(encoding="utf-8").count("<edge ")
        assert a == b, v


def test_both_versions_route_every_trip() -> None:
    res = greater_noida_check(write=False)
    for v in ("current", "signalized"):
        assert res[v]["lefthand"] is True
        assert res[v]["trips"] > 1000 and res[v]["failed"] == 0, res[v]
    assert res["current"]["junction_types"].get("traffic_light", 0) == 0
    assert res["signalized"]["junction_types"]["traffic_light"] > 0
