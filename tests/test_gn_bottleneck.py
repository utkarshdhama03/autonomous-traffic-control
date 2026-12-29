from __future__ import annotations

import sumolib

from atcs.config import SimSpec
from atcs.evaluation import gn_bottleneck as g
from atcs.evaluation.gn_demand import COUNTS, location_edges


def test_stages_cover_count_section_in_both_directions() -> None:
    import yaml

    net = sumolib.net.readNet(str(g.NET))
    geo = g.stage_edges(net)
    loc = next(
        x
        for x in yaml.safe_load(COUNTS.read_text(encoding="utf-8"))["locations"]
        if x["name"] == "pari_alpha"
    )
    section = set(location_edges(g.NET, loc))
    assert section & set(geo["pari_to_alpha"]) and section & set(geo["alpha_to_pari"])
    assert not set(geo["pari_to_alpha"]) & set(geo["alpha_to_pari"])
    st = geo["stages"]
    assert set(st["road"]) <= set(st["road_merges"]) <= set(st["road_pari"]) <= set(st["road_both"])
    assert set(geo["rings"]["pari_chowk"]).isdisjoint(geo["rings"]["alpha_circle"])


def test_sublane_option_reaches_sumo_command(tmp_path) -> None:  # type: ignore[no-untyped-def]
    from atcs.scenarios.demand import Demand
    from atcs.sim.runner import SimRunner

    d = Demand(trips=[], blockers=[], speed_changes=[], route_file=tmp_path / "x.rou.xml")

    cmd = SimRunner(
        tmp_path / "n.net.xml", d, SimSpec(lateral_resolution=0.8), 0, tmp_path
    ).command()  # type: ignore[arg-type]
    assert cmd[cmd.index("--lateral-resolution") + 1] == "0.8"
    plain = SimRunner(tmp_path / "n.net.xml", d, SimSpec(), 0, tmp_path).command()  # type: ignore[arg-type]
    assert "--lateral-resolution" not in plain
