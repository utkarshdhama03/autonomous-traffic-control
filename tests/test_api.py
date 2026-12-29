from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from atcs.api import catalog, results
from atcs.api.app import create_app
from atcs.api.worker import LiveRun


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    with TestClient(create_app(web=Path("does-not-exist"))) as c:
        yield c


def wait(
    client: TestClient, ok: Callable[[dict[str, Any]], bool], timeout: float = 60
) -> dict[str, Any]:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        s = client.get("/api/sim").json()
        if ok(s):
            return dict(s)
        time.sleep(0.02)
    raise AssertionError(f"timeout; status {s['status']}, log {s['log'][-3:]}")


def start(client: TestClient, scenario: str = "single/single4p_high", seed: int = 0) -> int:
    prev = client.get("/api/sim").json()["run_id"]
    body = {"scenario": scenario, "controller": "actuated", "seed": seed}
    assert client.post("/api/sim/start", json=body).status_code == 202
    return int(wait(client, lambda s: s["run_id"] > prev and s["status"] == "running")["run_id"])


def test_catalog_and_tuning(client: TestClient) -> None:
    c = client.get("/api/catalog").json()
    by_id = {s["id"]: s for s in c["scenarios"]}
    assert not any(i.startswith(("train/", "probe/")) for i in by_id)
    assert by_id["grid4p/normal"]["tuned"]["actuated"] == "results/tuning_grid4p/tuned.yaml"
    assert by_id["normal"]["tuned"]["actuated"] == "results/tuning/tuned.yaml"
    gn = "results/tuning_greater_noida/tuned.yaml"
    assert by_id["greater_noida/normal_signalized"]["tuned"]["actuated"] == gn
    assert by_id["greater_noida/low_signalized"]["tuned"]["actuated"] is None  # said openly


def test_network_geometry_matches_signals(client: TestClient) -> None:
    n = client.get("/api/network", params={"scenario": "single/single4p_high"}).json()
    (sig,) = n["signals"]
    assert len(sig["phases"]) == 4 and len(sig["links"]) == 16
    assert client.get("/api/network", params={"scenario": "../x"}).status_code == 404


def test_background_map_lies_under_the_simulated_roads(client: TestClient) -> None:
    sid = "greater_noida/normal_signalized"
    b = client.get("/api/basemap", params={"scenario": sid}).json()
    assert len(b["areas"]["building"]) > 10_000
    pari = next(
        p
        for p in client.get("/api/network", params={"scenario": sid}).json()["places"]
        if p["name"] == "Pari Chowk"
    )
    # the OSM roundabout ways named Pari Chowk surround the simulated junction
    ring = [p for _, name, p in b["roads"] if name == "Pari Chowk"]
    near = [
        abs(x - pari["x"]) + abs(y - pari["y"])
        for p in ring
        for x, y in zip(p[::2], p[1::2], strict=True)
    ]
    assert near and min(near) < 100
    assert client.get("/api/basemap", params={"scenario": "grid4p/normal"}).json() is None


def test_greater_noida_signals_have_their_real_names(client: TestClient) -> None:
    n = client.get("/api/network", params={"scenario": "greater_noida/normal_signalized"}).json()
    names = [s["name"] for s in n["signals"]]
    assert len(set(names)) == len(names) == 9
    assert {"Pari Chowk", "LG Chowk", "Yamaha Cut"} <= set(names)


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("start", {"scenario": "nope"}),
        ("start", {"scenario": "normal", "controller": "nope"}),
        ("start", {"scenario": "normal", "seed": 20_000}),  # test split must not be watched
        ("speed", {"value": 0}),
        ("hold", {"tls": "A0", "phase": -1}),
    ],
)
def test_bad_input_rejected(client: TestClient, path: str, body: dict[str, Any]) -> None:
    assert client.post(f"/api/sim/{path}", json=body).status_code == 422


def test_foreign_host_and_origin_refused(client: TestClient) -> None:
    assert client.get("/api/sim", headers={"host": "evil.example"}).status_code == 400
    with (
        pytest.raises(Exception),  # noqa: B017 - closed before accept
        client.websocket_connect("/ws", headers={"origin": "http://evil.example"}),
    ):
        pass


def test_override_goes_through_yellow_and_all_red(client: TestClient) -> None:
    start(client)
    client.post("/api/sim/speed", json={"value": 20})
    s = wait(client, lambda s: s["view"] and s["view"]["t"] > 30)
    tls, sig = next(iter(s["view"]["signals"].items()))
    wanted = 1 if sig["target"] != 1 else 3  # a protected-left phase actuated rarely serves
    seen: list[str] = []
    with client.websocket_connect("/ws") as ws:
        client.post("/api/sim/hold", json={"tls": tls, "phase": wanted})
        for _ in range(2000):
            v = ws.receive_json()["view"]["signals"][tls]
            if v["target"] == wanted and (not seen or seen[-1] != v["mode"]):
                seen.append(v["mode"])
            if v["mode"] == "green" and v["phase"] == wanted:
                break
    assert seen == ["yellow", "all_red", "green"]
    # the history is exact at any speed: 3 s yellow, then all-red, then the held phase
    (t0, *a), (t1, *b), (_, *c) = v["history"][-3:]
    assert (a[0], b[0], c) == ("yellow", "all_red", ["green", wanted]) and t1 - t0 >= 3
    assert v["source"] == "override" and v["hold"] == wanted
    client.post("/api/sim/auto", json={"tls": tls})
    s = wait(client, lambda s: s["view"]["signals"][tls]["hold"] is None)
    acts = [x["action"] for x in s["log"]]
    assert acts[-2:] == ["hold", "auto"]


def test_pause_speed_reset_and_errors(client: TestClient) -> None:
    rid = start(client)
    client.post("/api/sim/pause")
    t = wait(client, lambda s: s["status"] == "paused")["view"]["t"]
    time.sleep(0.7)
    assert client.get("/api/sim").json()["view"]["t"] == t
    client.post("/api/sim/hold", json={"tls": "nope", "phase": 0})
    s = wait(client, lambda s: not s["log"][-1]["ok"])
    assert "no signal nope" in s["log"][-1]["text"] and s["status"] == "paused"
    client.post("/api/sim/reset")
    s = wait(client, lambda s: s["run_id"] > rid and s["status"] == "running")
    assert s["view"]["t"] < max(t, 5)


def test_accident_and_emergency_are_not_counted_as_demand(client: TestClient) -> None:
    start(client)
    client.post("/api/sim/speed", json={"value": 50})
    before = wait(client, lambda s: s["view"]["t"] > 20)["view"]["metrics"]["scheduled"]
    client.post("/api/sim/accident", json={"duration": 60})
    client.post("/api/sim/emergency")
    s = wait(
        client,
        lambda s: (
            len(s["view"]["events"]) == 2
            and all(e["state"] != "waiting" for e in s["view"]["events"])
        ),
    )
    assert s["view"]["metrics"]["scheduled"] == before
    s = wait(client, lambda s: all(e["state"] == "over" for e in s["view"]["events"]))
    m = s["view"]["metrics"]
    assert m["in_network"] + m["waiting_to_enter"] + m["arrived"] == m["due"]


def test_random_accident_avoids_short_roundabout_roads() -> None:
    run = LiveRun("greater_noida/normal_current", "actuated", 0)
    try:
        roads = run.accident_roads()
        assert roads and min(run.net.getEdge(e).getLength() for e in roads) >= 20
        for _ in range(10):
            assert run.add_accident(None, 60) in roads
    finally:
        run.close()


def test_dead_simulation_process_is_reported_and_replaced() -> None:
    app = create_app(web=Path("does-not-exist"))
    with TestClient(app) as c:
        start(c)
        app.state.session._proc.kill()
        s = wait(c, lambda s: s["status"] == "error")
        assert "simulation process ended" in s["log"][-1]["text"]
        assert c.post("/api/sim/pause").status_code == 409
        c.post("/api/sim/start", json={"scenario": "single/single4p_high"})
        wait(c, lambda s: s["status"] == "running")


def test_live_run_matches_the_evaluation_path(client: TestClient, tmp_path: Path) -> None:
    """Same scenario, controller and seed: the dashboard must show what an evaluation computes."""
    from atcs.config import ShieldSpec, SimSpec
    from atcs.controllers.baselines import make_controller
    from atcs.evaluation.episode import run_episode
    from atcs.signals.layer import SignalLayer

    start(client, seed=3)
    client.post("/api/sim/speed", json={"value": 100})
    s = wait(client, lambda s: s["status"] == "finished", timeout=120)
    spec = catalog.scenario_spec("single/single4p_high")
    params, _ = catalog.controller_params(spec.name, "actuated")
    layer = SignalLayer(make_controller("actuated", params, spec.name), SimSpec(), ShieldSpec(), 3)
    ref = run_episode(spec, 3, SimSpec(), tmp_path, hook=layer).summary
    for k in ("n_arrived", "mean_time_in_system", "mean_waiting", "sim_end"):
        assert s["final"][k] == pytest.approx(ref[k]), k
    live = s["view"]["metrics"]["mean_time_in_system"]
    assert live == pytest.approx(ref["mean_time_in_system"], abs=1.0)


def test_browser_checks_for_a_new_page(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text("page", encoding="utf-8")
    with TestClient(create_app(web=tmp_path)) as c:
        r = c.get("/")
        assert r.headers["cache-control"] == "no-cache"
        assert c.get("/", headers={"If-None-Match": r.headers["etag"]}).status_code == 304


def test_results_come_from_files(client: TestClient) -> None:
    ids = [r["id"] for r in client.get("/api/results").json()]
    rid = "results:final_grid6x6"
    assert rid in ids
    t = client.get(f"/api/results/{rid}").json()
    row = next(r for r in t["rows"] if (r["scenario"], r["controller"]) == ("ALL", "actuated"))
    text = Path("results/final_grid6x6.md").read_text(encoding="utf-8")
    assert f"| ALL | actuated | {row['values']['mean_time_in_system'][0]:.1f} [" in text
    assert t["meta"]["split"] == "test"
    diff = {(c["scenario"], c["controller"]): c for c in t["comparisons"]}
    mappo = diff["heldout_grid6x6_rush", "mappo"]
    assert mappo["best"] == "actuated"
    final = Path("results/final/final.md").read_text(encoding="utf-8")
    assert "{:+.1f} [{:+.1f}, {:+.1f}]".format(*mappo["diff"]) in final
    clear = next(r for r in t["rows"] if (r["scenario"], r["controller"]) == ("ALL", "ippo_s0"))
    assert clear["values"]["gridlock_rate"][0] == pytest.approx(100 / 30)
    assert client.get("/api/results/results:..%2Fsecret").status_code == 404
    assert results.discover(Path("nowhere"), Path("nowhere")) == {}
