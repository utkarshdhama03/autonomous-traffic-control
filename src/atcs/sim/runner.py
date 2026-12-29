"""Simulation wrapper around libsumo (headless) or traci (GUI).

One simulation per process (libsumo limitation). The runner owns the SUMO connection, applies
timed events, detects gridlock and produces survivorship-safe per-vehicle metrics.
"""

from __future__ import annotations

import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import Any, Protocol

import numpy as np
import pandas as pd
import traci.constants as tc

from atcs import sumo_paths
from atcs.config import SimSpec
from atcs.scenarios.demand import EMERGENCY_TYPE, EVENT_PREFIX, Demand


class StepHook(Protocol):
    """Called by the runner; used by the signal layer to drive traffic lights."""

    def on_start(self, runner: SimRunner) -> None: ...

    def on_step(self, runner: SimRunner) -> None:
        """Called before every simulation step, at time ``runner.time``."""


@dataclass
class EpisodeResult:
    vehicles: pd.DataFrame
    summary: dict[str, Any]
    queue_series: np.ndarray = field(repr=False)


def _backend(gui: bool) -> ModuleType:
    if gui:
        import traci

        return traci
    import libsumo

    return libsumo


class SimRunner:
    def __init__(
        self,
        net_file: Path,
        demand: Demand,
        sim: SimSpec,
        seed: int,
        out_dir: Path,
        *,
        gui: bool = False,
        demand_duration: float = 3600.0,
    ) -> None:
        self.net_file = net_file
        self.demand = demand
        self.sim = sim
        self.seed = seed
        self.out_dir = out_dir
        self.gui = gui
        self.demand_duration = demand_duration
        self.conn: Any = None
        self.time = 0.0
        self.tripinfo = out_dir / f"tripinfo_{seed}.xml"
        self.scheduled = {tr.id: tr for tr in demand.trips}
        self.n_scheduled = len(self.scheduled)
        self.last_depart = max((tr.depart for tr in demand.trips), default=0.0)
        self.arrived = 0
        self.departed = 0
        self.last_arrival_time = 0.0
        self.gridlock = False
        self.gridlock_time: float | None = None
        self.no_arrival_alarm = False  # the plain 300 s rule fired at some point
        self._still_since: float | None = None
        self.done = False
        self.lanes: list[str] = []
        self.queue: list[int] = []
        self.sim_wall = 0.0
        self.steps = 0
        self._speed_restore: dict[str, float] = {}
        self._active_changes: set[int] = set()

    # ----------------------------------------------------------------- lifecycle
    def command(self) -> list[str]:
        binary = sumo_paths.binary("sumo-gui" if self.gui else "sumo")
        cmd = [
            str(binary),
            "-n",
            str(self.net_file),
            "-r",
            str(self.demand.route_file),
            "--seed",
            str(self.seed),
            "--step-length",
            str(self.sim.step_length),
            "--time-to-teleport",
            "-1",
            "--no-step-log",
            "true",
            "--no-warnings",
            "true",
            "--tripinfo-output",
            str(self.tripinfo),
            "--tripinfo-output.write-unfinished",
            "true",
            "--end",
            str(self.sim.end_cap),
        ]
        if self.sim.emissions:
            cmd += ["--device.emissions.probability", "1"]
        if self.sim.lateral_resolution is not None:
            cmd += ["--lateral-resolution", str(self.sim.lateral_resolution)]
        if self.gui:
            cmd += ["--start", "true", "--delay", "50", "--quit-on-end", "true"]
        return cmd

    def start(self) -> None:
        self._wall0 = time.perf_counter()
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.conn = _backend(self.gui)
        self.conn.start(self.command())
        self.lanes = [ln for ln in self.conn.lane.getIDList() if not ln.startswith(":")]
        for ln in self.lanes:
            self.conn.lane.subscribe(ln, [tc.LAST_STEP_VEHICLE_HALTING_NUMBER])

    def close(self) -> None:
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    # ----------------------------------------------------------------- stepping
    def _apply_events(self) -> None:
        for i, ch in enumerate(self.demand.speed_changes):
            active = ch.start <= self.time < ch.end
            if active and i not in self._active_changes:
                self._active_changes.add(i)
                old = self.conn.lane.getMaxSpeed(f"{ch.edge}_0")
                self._speed_restore.setdefault(ch.edge, old)
                self.conn.edge.setMaxSpeed(ch.edge, old * ch.factor)
            elif not active and i in self._active_changes:
                self._active_changes.discard(i)
                self.conn.edge.setMaxSpeed(ch.edge, self._speed_restore[ch.edge])

    def step(self) -> None:
        self._apply_events()
        t0 = time.perf_counter()
        self.conn.simulationStep()
        self.sim_wall += time.perf_counter() - t0
        self.steps += 1
        self.time = float(self.conn.simulation.getTime())
        arrived_now = sum(
            1 for v in self.conn.simulation.getArrivedIDList() if not v.startswith(EVENT_PREFIX)
        )
        self.departed += sum(
            1 for v in self.conn.simulation.getDepartedIDList() if not v.startswith(EVENT_PREFIX)
        )
        if arrived_now:
            self.arrived += arrived_now
            self.last_arrival_time = self.time
        elif self.departed == self.arrived:
            # Empty network: the no-arrival clock only runs while vehicles are present.
            self.last_arrival_time = self.time
        subs = self.conn.lane.getAllSubscriptionResults()
        self.queue.append(sum(int(r[tc.LAST_STEP_VEHICLE_HALTING_NUMBER]) for r in subs.values()))
        self._check_end()

    def active_vehicles(self) -> int:
        """Demand vehicles in the network or overdue for insertion (events excluded)."""
        running = sum(1 for v in self.conn.vehicle.getIDList() if not v.startswith(EVENT_PREFIX))
        pending = sum(
            1 for v in self.conn.simulation.getPendingVehicles() if not v.startswith(EVENT_PREFIX)
        )
        return running + pending

    def _any_moving(self) -> bool:
        v = self.conn.vehicle
        return any(v.getSpeed(i) >= 0.1 for i in v.getIDList() if not i.startswith(EVENT_PREFIX))

    def _check_end(self) -> None:
        if self.arrived >= self.n_scheduled and self.time >= self.last_depart:
            self.done = True
            return
        if self.time >= self.sim.end_cap:
            self.done = True
            self.gridlock = True  # not drained by the cap
            self.gridlock_time = self.time
            return
        # no arrivals for the window while vehicles remain
        since = self.time - max(self.last_arrival_time, 0.0)
        if since < self.sim.gridlock_window or self.active_vehicles() == 0:
            self._still_since = None
            return
        self.no_arrival_alarm = True
        if self.sim.gridlock_requires_standstill:
            if self._any_moving():
                self._still_since = None
            elif self._still_since is None:
                self._still_since = self.time
            if (
                self._still_since is not None
                and self.time - self._still_since >= self.sim.gridlock_window
            ):
                self.done = self.gridlock = True
                self.gridlock_time = self.time
        else:
            self.done = True
            self.gridlock = True
            self.gridlock_time = self.time

    def finish(self) -> EpisodeResult:
        """Close SUMO and collect metrics after manual stepping (``start``/``step``)."""
        wall = time.perf_counter() - self._wall0
        self.close()
        return self._collect(wall)

    def run(self, hook: StepHook | None = None) -> EpisodeResult:
        wall0 = time.perf_counter()
        self.start()
        try:
            if hook is not None:
                hook.on_start(self)
            while not self.done:
                if hook is not None:
                    hook.on_step(self)
                self.step()
        finally:
            self.close()
        wall = time.perf_counter() - wall0
        return self._collect(wall)

    # ----------------------------------------------------------------- metrics
    def _collect(self, wall: float) -> EpisodeResult:
        end_time = self.time
        # Unfinished vehicles are charged up to the cap when the run ended by gridlock, so an
        # early stop never makes a jammed run look better than running it to the cap.
        charge_until = self.sim.end_cap if self.gridlock else end_time
        info: dict[str, dict[str, float]] = {}
        if self.tripinfo.exists():
            for _, el in ET.iterparse(self.tripinfo, events=("end",)):
                if el.tag != "tripinfo":
                    continue
                vid = el.get("id", "")
                if vid.startswith(EVENT_PREFIX):
                    el.clear()
                    continue
                rec = {
                    "depart": float(el.get("depart", "nan")),
                    "arrival": float(el.get("arrival", "-1")),
                    "waiting": float(el.get("waitingTime", "0")),
                    "stops": float(el.get("waitingCount", "0")),
                    "time_loss": float(el.get("timeLoss", "0")),
                    "route_length": float(el.get("routeLength", "0")),
                    "fuel_mg": float("nan"),
                    "co2_mg": float("nan"),
                }
                em = el.find("emissions")
                if em is not None:
                    rec["fuel_mg"] = float(em.get("fuel_abs", "nan"))
                    rec["co2_mg"] = float(em.get("CO2_abs", "nan"))
                info[vid] = rec
                el.clear()
        rows = []
        for vid, tr in self.scheduled.items():
            ti = info.get(vid)
            nan = float("nan")
            inserted = ti is not None and ti["depart"] >= 0
            arrived = ti is not None and ti["arrival"] >= 0
            # a vehicle scheduled after the run ended (cap shorter than demand) is charged 0
            end = ti["arrival"] if ti is not None and arrived else max(charge_until, tr.depart)
            depart = ti["depart"] if ti is not None and inserted else nan
            depart_delay = (depart - tr.depart) if inserted else (end - tr.depart)
            waiting_in_net = ti["waiting"] if ti is not None and inserted else 0.0
            rows.append(
                {
                    "id": vid,
                    "vtype": tr.vtype,
                    "scheduled_depart": tr.depart,
                    "inserted": inserted,
                    "arrived": arrived,
                    "depart": depart,
                    "end": end,
                    "time_in_system": end - tr.depart,
                    "depart_delay": depart_delay,
                    "waiting": depart_delay + waiting_in_net,
                    "stops": ti["stops"] if ti is not None else 0.0,
                    "time_loss": ti["time_loss"] if ti is not None else nan,
                    "route_length": ti["route_length"] if ti is not None else nan,
                    "fuel_mg": ti["fuel_mg"] if ti is not None else nan,
                    "co2_mg": ti["co2_mg"] if ti is not None else nan,
                }
            )
        veh = pd.DataFrame(rows)
        q = np.asarray(self.queue, dtype=float)
        ev = veh[veh.vtype == EMERGENCY_TYPE]
        summary: dict[str, Any] = {
            "n_scheduled": len(veh),
            "n_inserted": int(veh.inserted.sum()),
            "n_arrived": int(veh.arrived.sum()),
            "n_unfinished": int((~veh.arrived).sum()),
            "mean_time_in_system": float(veh.time_in_system.mean()),
            "mean_waiting": float(veh.waiting.mean()),
            "max_waiting": float(veh.waiting.max()),
            "mean_stops": float(veh.stops.mean()),
            "throughput": int(veh.arrived.sum()),
            "mean_queue": float(q.mean()) if q.size else 0.0,
            "max_queue": float(q.max()) if q.size else 0.0,
            "fuel_kg": float(veh.fuel_mg.sum() / 1e6) if self.sim.emissions else float("nan"),
            "co2_kg": float(veh.co2_mg.sum() / 1e6) if self.sim.emissions else float("nan"),
            "ev_count": len(ev),
            "ev_mean_time_in_system": float(ev.time_in_system.mean()) if len(ev) else float("nan"),
            "gridlock": bool(self.gridlock),
            "gridlock_time": self.gridlock_time,
            "no_arrival_alarm": bool(self.no_arrival_alarm),
            "sim_end": end_time,
            "sim_steps": self.steps,
            "wall_s": wall,
            "sim_steps_per_s": self.steps / self.sim_wall if self.sim_wall > 0 else float("nan"),
            "loop_steps_per_s": self.steps / wall if wall > 0 else float("nan"),
        }
        return EpisodeResult(veh, summary, q)


TIMING_KEYS = {
    "wall_s",
    "sim_steps_per_s",
    "loop_steps_per_s",
    "decision_latency_ms_mean",
    "decision_latency_ms_p95",
}
