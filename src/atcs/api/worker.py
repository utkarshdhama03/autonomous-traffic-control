"""The simulation process behind the live page.

It owns SUMO (libsumo allows one simulation per process) and talks to the API only through two
queues: commands in, snapshots out. Every snapshot is complete, so a dropped one costs nothing:
when the API is slow the worker skips frames instead of waiting.

The loop is the same as ``SimRunner.run``: ``SignalLayer`` acts, then SUMO steps. Vehicles added
from the dashboard carry the event prefix, so they are never counted in the metrics.
"""

from __future__ import annotations

import contextlib
import json
import multiprocessing as mp
import queue
import time
import traceback
from bisect import bisect_right
from pathlib import Path
from typing import Any

import numpy as np

from atcs.config import ShieldSpec, SimSpec
from atcs.scenarios.demand import EMERGENCY_TYPE, EVENT_PREFIX, Terminals, find_terminals

FRAME_S = 0.1  # at most 10 snapshots per second
IDLE_S = 0.5  # heartbeat while nothing moves
LOG_MAX = 300
MIN_ACCIDENT_ROAD_M = 20.0
HISTORY_S = 90.0  # signal history sent with every snapshot
WORK = Path("cache") / "dashboard"
KINDS = {"motorcycle": 1, "cycle": 1, "auto_rickshaw": 1, "bus": 2, "truck": 2, EMERGENCY_TYPE: 3}
FINAL_KEYS = (
    "n_scheduled",
    "n_arrived",
    "n_unfinished",
    "mean_time_in_system",
    "mean_waiting",
    "max_waiting",
    "mean_stops",
    "mean_queue",
    "gridlock",
    "sim_end",
)


class LiveRun:
    """One simulation, stepped from outside."""

    def __init__(self, scenario: str, controller: str, seed: int) -> None:
        import sumolib

        from atcs.api import catalog
        from atcs.controllers.baselines import make_controller
        from atcs.evaluation.episode import prepare
        from atcs.signals.layer import SignalLayer
        from atcs.sim.runner import SimRunner

        spec = catalog.scenario_spec(scenario)
        params, _ = catalog.controller_params(spec.name, controller)
        sim = SimSpec(gridlock_requires_standstill=spec.network.kind == "file")
        work = WORK / scenario.replace("/", "_")
        net_file, demand = prepare(spec, seed, work)
        self.net = sumolib.net.readNet(str(net_file))
        self.terms: Terminals = find_terminals(self.net)
        self.runner = SimRunner(
            net_file, demand, sim, seed, work, demand_duration=spec.demand.duration
        )
        self.layer: SignalLayer | None = None
        signals = catalog.network(scenario)["signals"]
        self.names: dict[str, str] = {s["id"]: s["name"] for s in signals}
        if signals:
            name = controller if controller in catalog.CONTROLLERS else "ppo"
            ctrl = make_controller(name, params, spec.name)
            self.layer = SignalLayer(ctrl, sim, ShieldSpec(), seed)
        self.forecaster: Any = None
        model = catalog.forecaster()
        if model is not None:
            from atcs.forecast.model import LiveForecaster

            self.forecaster = LiveForecaster(model, net_file)
        self.rng = np.random.default_rng([seed, 0xDA5B])
        self.departs = sorted(t.depart for t in demand.trips)
        self.depart_cum = np.concatenate([[0.0], np.cumsum(self.departs)])
        self.arrived_time_sum = 0.0  # sum of time in system over arrived vehicles
        self.arrived_depart_sum = 0.0
        self.kinds: dict[str, int] = {}
        self.numbers: dict[str, int] = {}
        self.events: dict[str, dict[str, Any]] = {}
        self.n_events = 0
        self.n_seen = 0
        self.history: dict[str, list[tuple[float, str, int]]] = {}  # since when, mode, phase
        self.final: dict[str, Any] | None = None
        self.last_view: dict[str, Any] = {}
        self.runner.start()
        try:
            if self.layer is not None:
                self.layer.on_start(self.runner)
        except BaseException:
            self.runner.close()
            raise

    # ------------------------------------------------------------------ stepping
    def step(self) -> None:
        if self.layer is not None:
            self.layer.on_step(self.runner)
            self._record(self.runner.time)
        self.runner.step()
        r = self.runner
        if self.forecaster is not None and not r.done:
            self.forecaster.step(r.conn, r.time)
        for v in r.conn.simulation.getArrivedIDList():
            self.kinds.pop(v, None)
            self.numbers.pop(v, None)
            tr = r.scheduled.get(v)
            if tr is not None:
                self.arrived_time_sum += r.time - tr.depart
                self.arrived_depart_sum += tr.depart
        if r.done:
            self.last_view = self.view()
            summary = r.finish().summary
            self.final = {k: _clean(summary[k]) for k in FINAL_KEYS}

    def _record(self, t: float) -> None:
        assert self.layer is not None
        for tid, sh in self.layer.shields.items():
            h = self.history.setdefault(tid, [])
            if not h or h[-1][1:] != (sh.mode.value, sh.phase):
                h.append((t, sh.mode.value, sh.phase))
            while len(h) > 1 and h[1][0] <= t - HISTORY_S:
                h.pop(0)

    def close(self) -> None:
        self.runner.close()

    # ------------------------------------------------------------------ manual actions
    def accident_roads(self) -> list[str]:
        # A single intersection has no interior roads; use its entry roads there.
        pool = self.terms.interior_edges or [o for o, _, _ in self.terms.origins]
        roads = [(e, self.net.getEdge(e)) for e in pool]
        return [
            e for e, r in roads if r.getLaneNumber() > 1 and r.getLength() >= MIN_ACCIDENT_ROAD_M
        ]

    def add_accident(self, edge: str | None, duration: float) -> str:
        conn = self.runner.conn
        if edge is None:
            cands = self.accident_roads()
            if not cands:
                raise ValueError("this network has no road suited for an accident")
            edge = cands[int(self.rng.integers(len(cands)))]
        elif not self.net.hasEdge(edge) or not self.net.getEdge(edge).allows("passenger"):
            raise ValueError(f"unknown road {edge}")
        length = float(self.net.getEdge(edge).getLength())
        if length < MIN_ACCIDENT_ROAD_M:
            raise ValueError("this road is too short for an accident")
        vid = self._event_id("accident")
        vtype = f"{vid}_type"
        conn.vehicletype.copy("car", vtype)
        conn.vehicletype.setColor(vtype, (130, 130, 130, 255))
        lane, pos = 0, length * 0.5
        conn.route.add(f"{vid}_route", [edge])
        conn.vehicle.add(
            vid,
            f"{vid}_route",
            typeID=vtype,
            departLane=str(lane),
            departPos=f"{pos:.1f}",
            departSpeed="0",
            arrivalPos="max",
        )
        conn.vehicle.setStop(vid, edge, pos=pos, laneIndex=lane, duration=duration)
        self.events[vid] = {"kind": "accident", "edge": edge}
        return edge

    def add_emergency(self) -> tuple[str, str]:
        conn = self.runner.conn
        pairs = [
            (o, d)
            for o, _, node in self.terms.origins
            for d, _, _, _, dnode in self.terms.destinations
            if d in self.terms.reach.get(o, frozenset()) and node != dnode
        ]
        for i in self.rng.permutation(len(pairs))[:20]:
            origin, dest = pairs[int(i)]
            route = conn.simulation.findRoute(origin, dest, EMERGENCY_TYPE).edges
            if len(route) > 1:
                break
        else:
            raise ValueError("found no route for an emergency vehicle")
        vid = self._event_id("emergency")
        conn.route.add(f"{vid}_route", list(route))
        conn.vehicle.add(
            vid, f"{vid}_route", typeID=EMERGENCY_TYPE, departLane="best", departSpeed="max"
        )
        self.events[vid] = {"kind": "emergency", "edge": origin}
        return origin, dest

    def _event_id(self, kind: str) -> str:
        self.n_events += 1
        return f"{EVENT_PREFIX}live_{kind}{self.n_events}"

    def set_hold(self, tls: str, phase: int | None) -> None:
        if self.layer is None or tls not in self.layer.ns.tls:
            raise ValueError(f"no signal {tls}")
        if phase is None:
            self.layer.override.release(tls, self.runner.time)
        elif 0 <= phase < self.layer.ns.tls[tls].n_phases:
            self.layer.override.hold(tls, phase, self.runner.time)
        else:
            raise ValueError(f"signal {tls} has no phase {phase}")

    # ------------------------------------------------------------------ view
    def view(self) -> dict[str, Any]:
        if self.runner.done and self.last_view:
            return self.last_view
        conn, t = self.runner.conn, self.runner.time
        vehicles, live = [], set()
        for v in conn.vehicle.getIDList():
            live.add(v)
            kind = self.kinds.get(v)
            if kind is None:
                ev = self.events.get(v)
                kind = 4 if ev and ev["kind"] == "accident" else None
                if kind is None and v.startswith(EVENT_PREFIX) and ev is None:
                    kind = 4  # accident or construction from the scenario file
                if kind is None:
                    kind = KINDS.get(conn.vehicle.getTypeID(v), 0)
                self.kinds[v] = kind
                self.n_seen += 1
                self.numbers[v] = self.n_seen
            x, y = conn.vehicle.getPosition(v)
            vehicles.append(
                [
                    round(x, 1),
                    round(y, 1),
                    round(conn.vehicle.getAngle(v)),
                    kind,
                    self.numbers[v],
                ]
            )
        pending = set(conn.simulation.getPendingVehicles())
        signals: dict[str, Any] = {}
        if self.layer is not None:
            for tid, sh in self.layer.shields.items():
                signals[tid] = {
                    "state": self.layer.last_state.get(tid, sh.state()),
                    "mode": sh.mode.value,
                    "phase": sh.phase,
                    "target": sh.target,
                    "source": self.layer.source.get(tid, "controller"),
                    "hold": self.layer.override.request(tid),
                    "history": self.history.get(tid, []),
                }
        return {
            "t": t,
            "vehicles": vehicles,
            "signals": signals,
            "metrics": self._metrics(t),
            "forecast": self._forecast(),
            "events": [
                {
                    "kind": e["kind"],
                    "edge": e["edge"],
                    "state": "active" if v in live else "waiting" if v in pending else "over",
                }
                for v, e in self.events.items()
            ],
        }

    def _forecast(self) -> dict[str, Any] | None:
        """Percent full per road (sorted by road id): now and 5, 10, 15 minutes ahead."""
        f = self.forecaster
        if f is None:
            return None
        now, ahead = f.now, f.forecast
        return {
            "now": None if now is None else np.rint(now * 100).astype(int).tolist(),
            "ahead": None if ahead is None else np.rint(ahead.T * 100).astype(int).tolist(),
        }

    def _metrics(self, t: float) -> dict[str, Any]:
        r = self.runner
        due = bisect_right(self.departs, t)  # scheduled so far, entered or not
        open_sum = (due - r.arrived) * t - (float(self.depart_cum[due]) - self.arrived_depart_sum)
        return {
            "scheduled": r.n_scheduled,
            "due": due,
            "arrived": r.arrived,
            "in_network": r.departed - r.arrived,
            "waiting_to_enter": due - r.departed,
            "halting": r.queue[-1] if r.queue else 0,
            "mean_time_in_system": (self.arrived_time_sum + open_sum) / due if due else None,
        }


def _clean(v: Any) -> Any:
    if isinstance(v, float) and v != v:
        return None
    return v.item() if isinstance(v, np.generic) else v


class Worker:
    def __init__(self, commands: Any, snapshots: Any) -> None:
        self.commands, self.snapshots = commands, snapshots
        self.run: LiveRun | None = None
        self.config: dict[str, Any] = {}
        self.status = "idle"
        self.speed = 5.0
        self.log: list[dict[str, Any]] = []
        self.n_log = 0
        self.run_id = 0
        self.last_frame = 0.0
        self.due = 0.0

    # ------------------------------------------------------------------ output
    def note(self, action: str, text: str, ok: bool = True) -> None:
        self.n_log += 1
        t = self.run.runner.time if self.run is not None else None
        self.log.append({"n": self.n_log, "t": t, "action": action, "text": text, "ok": ok})
        del self.log[:-LOG_MAX]

    def publish(self) -> None:
        snap: dict[str, Any] = {
            "status": self.status,
            "speed": self.speed,
            "run_id": self.run_id,
            "config": self.config,
            "log": self.log,
            "view": self.run.view() if self.run is not None else None,
            "final": self.run.final if self.run is not None else None,
        }
        self.last_frame = time.monotonic()
        # If the API is behind, drop this one: the next snapshot replaces it.
        with contextlib.suppress(queue.Full):
            self.snapshots.put_nowait(json.dumps(snap, allow_nan=False))

    # ------------------------------------------------------------------ commands
    def handle(self, cmd: dict[str, Any]) -> bool:
        op = cmd["op"]
        if op == "quit":
            return False
        try:
            self._apply(op, cmd)
        except Exception as e:
            self.note(op, str(e) or type(e).__name__, ok=False)
            if op in ("start", "reset"):
                traceback.print_exc()
                self.status = "error"
        self.due = time.monotonic()
        self.publish()
        return True

    def _apply(self, op: str, cmd: dict[str, Any]) -> None:
        if op == "start":
            self._load(cmd["config"], "start")
            return
        if op == "speed":
            self.speed = float(cmd["value"])
            self.note(op, f"Speed set to {self.speed:g}x")
            return
        if op == "reset":
            if not self.config:
                raise ValueError("nothing to reset: start a simulation first")
            self._load(self.config, "reset")
            return
        run = self.run
        if run is None or run.runner.done or self.status not in ("running", "paused"):
            raise ValueError("no simulation is running")
        if op in ("pause", "resume"):
            self.status = "paused" if op == "pause" else "running"
            self.note(op, "Paused" if op == "pause" else "Resumed")
        elif op == "accident":
            edge = run.add_accident(cmd.get("edge"), float(cmd["duration"]))
            self.note(op, f"Accident on road {edge} for {cmd['duration']:g} s")
        elif op == "emergency":
            o, d = run.add_emergency()
            self.note(op, f"Emergency vehicle from {o} to {d}")
        elif op == "hold":
            run.set_hold(cmd["tls"], int(cmd["phase"]))
            self.note(op, f"{run.names[cmd['tls']]}: hold phase {int(cmd['phase']) + 1}")
        elif op == "auto":
            run.set_hold(cmd["tls"], None)
            self.note(op, f"{run.names[cmd['tls']]}: back to automatic")
        else:
            raise ValueError(f"unknown command {op}")

    def _load(self, config: dict[str, Any], action: str) -> None:
        if self.run is not None:
            self.run.close()
            self.run = None
        self.config, self.status = config, "loading"
        self.run_id += 1
        self.publish()
        self.run = LiveRun(config["scenario"], config["controller"], config["seed"])
        self.status = "running"
        from atcs.api import catalog

        s = catalog.scenarios()[config["scenario"]]
        self.note(
            action,
            f"{'Started' if action == 'start' else 'Reset'}: {s['group']}, {s['label']}. "
            f"{catalog.controllers()[config['controller']]}, traffic pattern {config['seed']}",
        )

    # ------------------------------------------------------------------ loop
    def loop(self) -> None:
        parent = mp.parent_process()
        self.publish()
        while parent is None or parent.is_alive():
            now = time.monotonic()
            running = self.status == "running"
            wait = max(0.0, self.due - now) if running else IDLE_S
            try:
                cmd = self.commands.get(timeout=wait) if wait > 0 else self.commands.get_nowait()
            except queue.Empty:
                cmd = None
            if cmd is not None:
                if not self.handle(cmd):
                    break
                continue
            if self.status == "running" and self.run is not None:
                try:
                    self.run.step()
                except Exception as e:  # SUMO failed: keep the process and say so
                    traceback.print_exc()
                    self.status = "error"
                    self.note("simulation", f"Simulation stopped: {e}", ok=False)
                    self.run.close()
                    self.run = None
                    self.publish()
                    continue
                if self.run.final is not None:
                    self.status = "finished"
                    self.note("simulation", "Simulation finished")
                    self.publish()
                    continue
                self.due = max(self.due + 1.0 / self.speed, time.monotonic() - 0.25)
                if time.monotonic() - self.last_frame >= FRAME_S:
                    self.publish()
            else:
                self.publish()
        if self.run is not None:
            self.run.close()


def worker_main(commands: Any, snapshots: Any) -> None:
    Worker(commands, snapshots).loop()
